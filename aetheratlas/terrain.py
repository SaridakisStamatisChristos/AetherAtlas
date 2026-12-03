"""Offline licensed raster terrain. Normalize masks before any resampling.

Rasterio is an optional dependency. All reads are local, bounded and tiled.
Coordinates/contours are sampled on a declared grid; heights are in metres.
"""
from pathlib import Path
import math
import os
import shutil
import tempfile
from contextlib import contextmanager
import numpy as np
from .project import canonical, atomic_write, file_sha, read_json, local_path, fail, MAX_DATA

SOURCE_PIXELS=100_000_000
OUTPUT_PIXELS=2048*2048
TILE=256
MAX_NORMALIZED=512*1024*1024

@contextmanager
def local_raster(path):
    import rasterio
    p=Path(path).resolve()
    if not p.is_file() or p.suffix.lower() not in (".tif",".tiff"):
        fail("terrain requires a local GeoTIFF file")
    with p.open("rb") as stream:
        if stream.read(4) not in (b"II*\0",b"MM\0*",b"II+\0",b"MM\0+"):
            fail("terrain requires a genuine TIFF header")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_CACHEMAX=32*1024*1024,PROJ_NETWORK="OFF",CPL_VSIL_CURL_ALLOWED_EXTENSIONS=""):
        with rasterio.open(p,driver="GTiff",sharing=False) as ds:
            if ds.driver!="GTiff" or ds.count!=1 or not ds.crs or ds.crs.to_epsg() is None:
                fail("terrain requires a single-band GeoTIFF with explicit EPSG CRS")
            if ds.width<2 or ds.height<2 or ds.width*ds.height>SOURCE_PIXELS:
                fail("terrain source dimensions exceed budget")
            if np.dtype(ds.dtypes[0]).kind not in "iuf":
                fail("terrain source must contain numeric elevations")
            if not all(math.isfinite(x) for x in ds.transform) or abs(ds.transform.determinant)<1e-20:
                fail("invalid terrain geotransform")
            yield ds

def windows(width,height):
    from rasterio.windows import Window
    for y in range(0,height,TILE):
        for x in range(0,width,TILE):
            yield Window(x,y,min(TILE,width-x),min(TILE,height-y))

def inventory(ds):
    nd=ds.nodata
    return {"width":ds.width,"height":ds.height,"epsg":ds.crs.to_epsg(),
            "affine":list(ds.transform)[:6],"dtype":ds.dtypes[0],
            "nodata":"NaN" if nd is not None and math.isnan(nd) else nd}

def prepare(source,destination,*,license,locator,datum,unit="m",kind="elevation",positive_down=False):
    import rasterio
    source=Path(source).resolve();dest=Path(destination).resolve()
    if not source.is_file() or source.stat().st_size>MAX_DATA:
        fail("terrain input missing or over byte cap")
    if any(Path(str(source)+suffix).exists() for suffix in (".msk",".aux.xml",".ovr")):
        fail("external raster sidecars are not supported; internalize masks/georeferencing into GeoTIFF")
    if any(not isinstance(x,str) or not x.strip() or len(x)>1000 for x in (license,locator,datum)):
        fail("terrain requires explicit license, source locator and vertical datum")
    if unit not in ("m","ft") or kind not in ("elevation","bathymetry") or type(positive_down) is not bool or (positive_down and kind!="bathymetry"):
        fail("invalid vertical unit or depth convention")
    if dest.exists():
        fail("terrain destination already exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-terrain-",dir=dest.parent))
    try:
        raw=stage/"source.tif"
        before=file_sha(source)
        shutil.copyfile(source,raw)
        if file_sha(raw)!=before or file_sha(source)!=before:
            fail("terrain source changed during copy")
        target=stage/"height-metres.tif"
        count=0
        with local_raster(raw) as ds:
            meta=inventory(ds)
            if shutil.disk_usage(stage).free<ds.width*ds.height*4+32*1024*1024:
                fail("insufficient disk for bounded normalized DEM")
            # Normalize nodata and explicit internal mask together before warp.
            # GDAL's nodata override can otherwise ignore an internal mask.
            with rasterio.open(target,"w",driver="GTiff",width=ds.width,height=ds.height,count=1,
                               dtype="float32",crs=ds.crs,transform=ds.transform,nodata=float("nan"),
                               tiled=True,blockxsize=TILE,blockysize=TILE,compress="deflate",predictor=3) as out:
                for win in windows(ds.width,ds.height):
                    z=ds.read(1,window=win,out_dtype="float64")
                    ok=(ds.read_masks(1,window=win)>0)&np.isfinite(z)
                    if ds.nodata is not None and not math.isnan(ds.nodata):
                        ok &= z!=ds.nodata
                    z*=.3048 if unit=="ft" else 1.
                    if positive_down:
                        z=-z
                    if np.any(np.abs(z[ok])>1e7):
                        fail("terrain height exceeds supported numeric range")
                    z[~ok]=np.nan
                    count+=int(ok.sum())
                    out.write(z.astype(np.float32),1,window=win)
        if not count:
            fail("terrain contains no valid heights")
        if target.stat().st_size>MAX_NORMALIZED:
            fail("normalized terrain exceeds disk cap")
        manifest={"schema_version":1,"source":"source.tif","source_sha256":before,
                  "normalized":"height-metres.tif","normalized_sha256":file_sha(target),
                  "license":license,"locator":locator,"vertical_datum":datum,"input_unit":unit,"unit":"m",
                  "kind":kind,"positive_down":positive_down,"valid_source_cells":count,"source_grid":meta}
        atomic_write(stage/"terrain.json",canonical(manifest))
        verify(stage)
        if dest.exists():
            fail("terrain destination appeared during preparation")
        os.rename(stage,dest)
        return manifest
    finally:
        if stage.exists():
            shutil.rmtree(stage)

def verify(root):
    root=Path(root).resolve()
    m=read_json(local_path(root,"terrain.json"))
    required={"schema_version","source","source_sha256","normalized","normalized_sha256","license","locator","vertical_datum","input_unit","unit","kind","positive_down","valid_source_cells","source_grid"}
    if not isinstance(m,dict) or set(m)!=required or m["schema_version"]!=1 or m["source"]!="source.tif" or m["normalized"]!="height-metres.tif" or m["unit"]!="m":
        fail("invalid terrain manifest")
    if any(not isinstance(m[x],str) or not m[x].strip() for x in ("license","locator","vertical_datum")) or m["input_unit"] not in ("m","ft") or m["kind"] not in ("elevation","bathymetry") or type(m["positive_down"]) is not bool or (m["positive_down"] and m["kind"]!="bathymetry"):
        fail("invalid terrain provenance")
    raw=local_path(root,m["source"]);norm=local_path(root,m["normalized"])
    if raw.stat().st_size>MAX_DATA or norm.stat().st_size>MAX_NORMALIZED or file_sha(raw)!=m["source_sha256"] or file_sha(norm)!=m["normalized_sha256"]:
        fail("terrain checksum or byte budget mismatch")
    with local_raster(raw) as ds:
        if inventory(ds)!=m["source_grid"] or type(m["valid_source_cells"]) is not int or not 0<m["valid_source_cells"]<=ds.width*ds.height:
            fail("terrain source grid metadata mismatch")
    with local_raster(norm) as ds:
        if ds.dtypes[0]!="float32" or ds.nodata is None or not math.isnan(ds.nodata) or any(inventory(ds)[k]!=m["source_grid"][k] for k in ("width","height","epsg","affine")):
            fail("normalized terrain grid metadata mismatch")
    return m

def target_grid(epsg,bounds,width,height):
    from rasterio.transform import from_bounds
    from rasterio.crs import CRS
    if type(epsg) is not int or not (epsg in (4326,3857,3035,3413,3031) or 32601<=epsg<=32660 or 32701<=epsg<=32760):
        fail("target CRS not allowlisted: 4326,3857,3035,3413,3031,326xx/327xx")
    if type(width) is not int or type(height) is not int or not 2<=width<=2048 or not 2<=height<=2048 or width*height>OUTPUT_PIXELS:
        fail("terrain output grid outside 2–2048 pixel bounds")
    if len(bounds)!=4 or not all(type(v) in (float,int) and math.isfinite(v) for v in bounds):
        fail("invalid terrain output bounds")
    w,s,e,n=bounds
    if not w<e or not s<n or (epsg==4326 and not (-180<=w<e<=180 and -90<=s<n<=90)):
        fail("invalid terrain output extent")
    return CRS.from_epsg(epsg),from_bounds(*bounds,width,height)

def sample(root,epsg,bounds,width,height,resampling="bilinear"):
    from rasterio.vrt import WarpedVRT
    from rasterio.enums import Resampling
    m=verify(root)
    if resampling not in ("nearest","bilinear"):
        fail("terrain resampling must be nearest or bilinear")
    crs,affine=target_grid(epsg,bounds,width,height)
    z=np.full((height,width),np.nan,dtype=np.float32)
    with local_raster(local_path(Path(root).resolve(),m["normalized"])) as ds:
        with WarpedVRT(ds,crs=crs,transform=affine,width=width,height=height,
                       dtype="float32",src_nodata=float("nan"),nodata=float("nan"),
                       resampling=getattr(Resampling,resampling),warp_mem_limit=32) as vrt:
            for win in windows(width,height):
                arr=vrt.read(1,window=win,masked=True).filled(np.nan)
                y,x=int(win.row_off),int(win.col_off)
                z[y:y+arr.shape[0],x:x+arr.shape[1]]=arr
    z[~np.isfinite(z)]=np.nan
    return z,affine,m

def hillshade(z,dx,dy,azimuth=315.,elevation=45.):
    if not all(math.isfinite(v) for v in (dx,dy,azimuth,elevation)) or dx<=0 or dy<=0 or not 0<=azimuth<360 or not 0<elevation<=90 or z.ndim!=2 or min(z.shape)<2:
        fail("invalid hillshade grid or sun angles")
    z=np.asarray(z,dtype=np.float64)
    row_grad,east_grad=np.gradient(z,dy,dx)
    north_grad=-row_grad
    az,el=map(math.radians,(azimuth,elevation))
    east,north,up=math.sin(az)*math.cos(el),math.cos(az)*math.cos(el),math.sin(el)
    with np.errstate(invalid="ignore",over="ignore"):
        result=np.maximum(0,(up-east_grad*east-north_grad*north)/np.sqrt(1+east_grad**2+north_grad**2))
    result[~np.isfinite(z)]=np.nan
    return result

def colorize(z,shade=None):
    levels=np.array([-6000,-2000,-500,0,100,500,2000,5000],dtype=float)
    colors=np.array([[9,33,66],[21,70,111],[86,145,179],[96,146,101],[151,173,110],[193,174,116],[155,123,95],[247,246,240]],dtype=float)
    ok=np.isfinite(z)
    safe=np.where(ok,z,0)
    rgb=np.stack([np.interp(safe,levels,colors[:,i]) for i in range(3)],axis=-1)
    if shade is not None:
        # Cells without a usable gradient retain their valid height/color,
        # not a false zero shade. Explicit alpha still masks invalid heights.
        rgb*=np.where(np.isfinite(shade),.35+.65*shade,1.)[...,None]
    rgba=np.empty((*z.shape,4),dtype=np.uint8)
    rgba[:,:,:3]=np.rint(np.clip(rgb,0,255)).astype(np.uint8)
    rgba[:,:,3]=np.where(ok,255,0).astype(np.uint8)
    rgba[~ok,:3]=0
    return rgba

def contours(z,affine,epsg,levels):
    """Deterministic marching squares with bilinear saddle disambiguation.
    Output CRS84 line fragments; invalid-height cells are not interpolated.
    """
    from pyproj import Transformer
    if not isinstance(levels,(list,tuple)) or len(levels)>64 or any(type(x) not in (int,float) or not math.isfinite(x) for x in levels):
        fail("contour levels must be at most 64 finite metre heights")
    if z.ndim!=2 or min(z.shape)<2 or z.size>OUTPUT_PIXELS:
        fail("contour grid outside bounds")
    inv=Transformer.from_crs(epsg,4326,always_xy=True)
    finite=np.isfinite(z)
    good=finite[:-1,:-1]&finite[:-1,1:]&finite[1:,1:]&finite[1:,:-1]
    corners=(z[:-1,:-1],z[:-1,1:],z[1:,1:],z[1:,:-1])
    features=[]
    offsets=((0,0),(1,0),(1,1),(0,1))
    for k,level in enumerate(sorted(set(levels))):
        code=sum(((arr>=level).astype(np.uint8)<<i) for i,arr in enumerate(corners))
        for y,x in zip(*np.nonzero(good&(code!=0)&(code!=15))):
            vals=[float(arr[y,x]) for arr in corners]
            hits={}
            for i in range(4):
                j=(i+1)%4
                a,b=vals[i],vals[j]
                if (a>=level)==(b>=level):
                    continue
                t=(level-a)/(b-a)
                u,v=offsets[i];U,V=offsets[j]
                px,py=affine*(x+.5+u+(U-u)*t,y+.5+v+(V-v)*t)
                lon,lat=inv.transform(px,py,errcheck=True)
                if not math.isfinite(lon) or not math.isfinite(lat) or not -90<=lat<=90:
                    fail("contour inverse outside CRS84")
                hits[i]=[(lon+180)%360-180,lat]
            if len(hits)==2:
                pairs=[tuple(hits)]
            elif len(hits)==4:
                q=(vals[0]-level)*(vals[2]-level)-(vals[1]-level)*(vals[3]-level)
                pairs=[(0,1),(2,3)] if q>=0 else [(0,3),(1,2)]
            else:
                continue
            for i,j in pairs:
                if hits[i]==hits[j]:
                    continue
                if len(features)>=100000:
                    fail("contour segment cap exceeded; reduce grid or levels")
                features.append({"type":"Feature","id":f"level-{k}-{y}-{x}-{i}","properties":{"elevation_m":level},
                                 "geometry":{"type":"LineString","coordinates":[hits[i],hits[j]]}})
    return {"type":"FeatureCollection","features":features}

def render(root,out,*,epsg,bounds,width,height,resampling="bilinear",azimuth=315.,elevation=45.,shade=True,levels=()):
    from PIL import Image
    from io import BytesIO
    out=Path(out)
    if out.suffix.lower()!=".png":
        fail("terrain output must be PNG")
    if shade and epsg==4326:
        fail("hillshade requires a projected metre grid, not angular degrees")
    z,affine,m=sample(root,epsg,bounds,width,height,resampling)
    if not np.any(np.isfinite(z)):
        fail("terrain extent has no valid height cells")
    light=hillshade(z,affine.a,-affine.e,azimuth,elevation) if shade else None
    rgba=colorize(z,light)
    buffer=BytesIO();Image.fromarray(rgba,"RGBA").save(buffer,format="PNG")
    contour_path=out.with_suffix(".contours.geojson")
    meta_path=out.with_suffix(".png.json")
    if out.exists() or meta_path.exists() or (levels and contour_path.exists()):
        fail("terrain output exists; choose a fresh name")
    contour_bytes=canonical(contours(z,affine,epsg,levels)) if levels else None
    info={"schema_version":1,"terrain":m,"epsg":epsg,"bounds":list(bounds),"affine":list(affine)[:6],
          "width":width,"height":height,"resampling":resampling,"valid_cells":int(np.isfinite(z).sum()),
          "minimum_m":float(np.nanmin(z)),"maximum_m":float(np.nanmax(z)),
          "hillshade":None if not shade else {"azimuth_degrees":azimuth,"elevation_degrees":elevation,"method":"Lambertian, projected metre grid gradients; projection distortion applies"},
          "nodata":"transparent alpha","contours":contour_path.name if levels else None}
    from .project import sha
    info["png_sha256"]=sha(buffer.getvalue())
    if contour_bytes is not None:
        info["contours_sha256"]=sha(contour_bytes)
    atomic_write(out,buffer.getvalue(),overwrite=False)
    if contour_bytes is not None:
        atomic_write(contour_path,contour_bytes,overwrite=False)
    atomic_write(meta_path,canonical(info),overwrite=False)
    return info
