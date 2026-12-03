import math
import numpy as np
import pytest
from aetheratlas.terrain import hillshade,contours,colorize
from aetheratlas.project import AtlasError

def test_analytic_plane_and_mask():
    y,x=np.mgrid[:8,:9]
    z=10.+.2*x*10-.3*y*10
    q=hillshade(z,10,10,90,45)
    expected=(math.sin(math.pi/4)-.2*math.cos(math.pi/4))/math.sqrt(1+.2**2+.3**2)
    assert np.allclose(q,expected)
    z[4,4]=np.nan
    q=hillshade(z,10,10,90,45)
    assert np.isnan(q[4,4])
    rgba=colorize(z,q)
    assert rgba[4,4,3]==0 and rgba[4,5,3]==255

def test_geotiff_prepare_reproject_and_contours(tmp_path):
    rasterio=pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    from aetheratlas.terrain import prepare,verify,sample,render
    from PIL import Image
    src=tmp_path/"plane.tif";aff=from_origin(500000,4000000,10,10)
    y,x=np.mgrid[:8,:9]
    values=(100+2*x-3*y).astype(np.float32)
    values[2,2]=-9999
    mask=np.full(values.shape,255,dtype=np.uint8);mask[3,3]=0
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
        with rasterio.open(src,"w",driver="GTiff",width=9,height=8,count=1,dtype="float32",crs="EPSG:32634",transform=aff,nodata=-9999) as ds:
            ds.write(values,1);ds.write_mask(mask)
    root=tmp_path/"terrain"
    m=prepare(src,root,license="Original test fixture",locator="synthetic planar test",datum="local test datum")
    assert m["valid_source_cells"]==70
    z,t,_=sample(root,32634,(500000,3999920,500090,4000000),9,8,"nearest")
    assert t==aff
    assert np.isnan(z[2,2]) and np.isnan(z[3,3]) and z[1,1]==99
    result=render(root,tmp_path/"terrain.png",epsg=32634,bounds=(500000,3999920,500090,4000000),width=9,height=8,resampling="nearest",levels=[100])
    assert result["valid_cells"]==70
    assert Image.open(tmp_path/"terrain.png").getpixel((2,2))[3]==0
    from pyproj import Transformer
    back=Transformer.from_crs(4326,32634,always_xy=True)
    doc=contours(z,t,32634,[100])
    assert doc["features"]
    for f in doc["features"]:
        for lon,lat in f["geometry"]["coordinates"]:
            px,py=back.transform(lon,lat)
            u,v=(~aff)*(px,py)
            assert 100+2*(u-.5)-3*(v-.5)==pytest.approx(100,abs=1e-6)
    p=root/"height-metres.tif"
    p.write_bytes(p.read_bytes()+b" ")
    with pytest.raises(AtlasError,match="checksum"):
        verify(root)

def test_bathymetry_vertical_units(tmp_path):
    rasterio=pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    from aetheratlas.terrain import prepare,sample
    p=tmp_path/"depth.tif"
    with rasterio.open(p,"w",driver="GTiff",width=2,height=2,count=1,dtype="float32",crs="EPSG:32634",transform=from_origin(500000,4000000,10,10)) as ds:
        ds.write(np.full((2,2),100,dtype=np.float32),1)
    root=tmp_path/"locked"
    prepare(p,root,license="Original",locator="synthetic",datum="test datum",kind="bathymetry",positive_down=True,unit="ft")
    z,_,_=sample(root,32634,(500000,3999980,500020,4000000),2,2,"nearest")
    assert np.allclose(z,-30.48)


def test_real_crs_reprojection(tmp_path):
    rasterio=pytest.importorskip("rasterio")
    from rasterio.transform import from_origin
    from rasterio.warp import transform_bounds
    from aetheratlas.terrain import prepare,sample
    p=tmp_path/"metric.tif"
    with rasterio.open(p,"w",driver="GTiff",width=32,height=32,count=1,dtype="float32",crs="EPSG:32634",transform=from_origin(500000,4000000,30,30)) as ds:
        ds.write(np.full((32,32),123,dtype=np.float32),1)
    root=tmp_path/"locked"
    prepare(p,root,license="Original",locator="synthetic",datum="test datum")
    bounds=transform_bounds(32634,4326,500000,3999040,500960,4000000,densify_pts=21)
    z,affine,_=sample(root,4326,bounds,32,32,"bilinear")
    assert np.isfinite(z).sum()>900
    assert np.allclose(z[np.isfinite(z)],123)
    assert affine.c==pytest.approx(bounds[0])
    assert affine.f==pytest.approx(bounds[3])
