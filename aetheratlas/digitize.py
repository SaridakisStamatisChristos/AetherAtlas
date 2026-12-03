"""Bounded scan georeferencing and polygon digitization.

Fits map raw pixel coordinates (top-left origin, x right/y down) into a
regional CRS84 longitude/latitude plane. This is not orthorectification.
"""
from __future__ import annotations

from io import BytesIO
import math
from typing import Literal
import numpy as np
from PIL import Image,UnidentifiedImageError
from pydantic import Field,model_validator
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from shapely.validation import explain_validity
from .project import StrictModel,Slug,Number,position,fail,sha
from .geo import GEOD,geometry

MAX_SCAN_BYTES=32*1024*1024
MAX_SCAN_PIXELS=24_000_000
EXT={"PNG":"png","JPEG":"jpg","TIFF":"tif"}

def probe_scan(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_SCAN_BYTES:
        fail("scan exceeds 32 MiB byte budget or is empty")
    try:
        with Image.open(BytesIO(raw),formats=list(EXT)) as image:
            w,h=image.size
            if min(w,h)<2 or w*h>MAX_SCAN_PIXELS or max(w,h)>12000 or getattr(image,"n_frames",1)!=1:
                fail("scan must be a single bounded image (24 megapixels maximum)")
            fmt=image.format
            image.load()
            return fmt,w,h
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError) as exc:
        fail(f"invalid or unsupported scan: {exc}")

def scan_preview(raw):
    """Serve a decoded PNG, never active uploaded content or a transformed original."""
    probe_scan(raw)
    with Image.open(BytesIO(raw)) as im:
        im=im.convert("RGB")
        im.thumbnail((1600,1600),Image.Resampling.LANCZOS)
        buf=BytesIO()
        im.save(buf,format="PNG")
        return buf.getvalue()

class Control(StrictModel):
    id:Slug
    pixel:list[Number]=Field(min_length=2,max_length=2)
    lonlat:list[Number]=Field(min_length=2,max_length=2)
    holdout:bool=False
    source_ids:list[Slug]=Field(min_length=1,max_length=100)

    @model_validator(mode="after")
    def valid(self):
        position(self.lonlat)
        return self

class Scan(StrictModel):
    id:Slug
    title:str=Field(min_length=1,max_length=200)
    source_id:Slug
    rights_attestation:str=Field(min_length=1,max_length=1000)
    rights_confirmed:Literal[True]
    sha256:str=Field(pattern=r"^[a-f0-9]{64}$")
    format:Literal["PNG","JPEG","TIFF"]
    width:int=Field(ge=2,le=12000)
    height:int=Field(ge=2,le=12000)
    method:Literal["affine","projective"]="affine"
    controls:list[Control]=Field(default_factory=list,max_length=128)

    @model_validator(mode="after")
    def valid(self):
        if self.width*self.height>MAX_SCAN_PIXELS:
            fail("scan pixel budget exceeded")
        if not self.rights_attestation.strip():
            fail("explicit scan reuse-rights attestation required")
        if len({c.id for c in self.controls})!=len(self.controls):
            fail("duplicate control point ID")
        for c in self.controls:
            if not (0<=c.pixel[0]<=self.width and 0<=c.pixel[1]<=self.height):
                fail("control point outside raw scan")
        return self

    @property
    def path(self):
        return "scans/"+self.sha256+"."+EXT[self.format]

def normalized(points):
    center=points.mean(axis=0)
    delta=points-center
    rms=float(np.sqrt(np.mean(np.sum(delta*delta,axis=1))))
    if rms<1e-12:
        fail("control points have zero or negligible spread")
    scale=math.sqrt(2)/rms
    matrix=np.array([[scale,0,-scale*center[0]],[0,scale,-scale*center[1]],[0,0,1.]])
    return delta*scale,matrix

def apply_matrix(matrix,points):
    p=np.asarray(points,dtype=np.float64)
    if p.ndim!=2 or p.shape[1]!=2 or not np.isfinite(p).all():
        fail("invalid coordinate matrix")
    result=np.column_stack([p,np.ones(len(p))])@matrix.T
    scale=result[:,2]
    if np.any(np.abs(scale)<1e-12):
        fail("transform crosses projective horizon")
    out=result[:,:2]/scale[:,None]
    if not np.isfinite(out).all():
        fail("nonfinite transformed coordinate")
    return out

def fit_scan(scan:Scan):
    controls=[c for c in scan.controls if not c.holdout]
    minimum=3 if scan.method=="affine" else 4
    if len(controls)<minimum:
        fail(f"{scan.method} fit needs at least {minimum} non-holdout control points")
    raw=np.array([c.pixel for c in controls],dtype=np.float64)
    geo=np.array([c.lonlat for c in controls],dtype=np.float64)
    if len(set(map(tuple,raw)))!=len(raw) or len(set(map(tuple,geo)))!=len(geo):
        fail("duplicate fitting control coordinates")
    if np.ptp(geo[:,0])>=180:
        fail("regional scan control points must not cross the dateline")
    x,tx=normalized(raw)
    y,ty=normalized(geo)
    if scan.method=="affine":
        design=np.column_stack([x,np.ones(len(x))])
        coeff,_,rank,s=np.linalg.lstsq(design,y,rcond=None)
        condition=float(s[0]/s[-1]) if s[-1]>0 else math.inf
        if rank!=3 or condition>1e8:
            fail("ill-conditioned affine control points")
        hn=np.vstack([coeff.T,[0.,0.,1.]])
    else:
        design=[]
        for (u,v),(a,b) in zip(x,y):
            design.extend([[u,v,1,0,0,0,-a*u,-a*v,-a],[0,0,0,u,v,1,-b*u,-b*v,-b]])
        matrix=np.array(design)
        _,s,vt=np.linalg.svd(matrix,full_matrices=matrix.shape[0]<matrix.shape[1])
        rank=int(np.sum(s>s[0]*1e-10))
        denominator=s[7] if len(s)>=8 else 0
        condition=float(s[0]/denominator) if denominator>0 else math.inf
        if rank<8 or condition>1e8 or (len(s)==9 and s[7]<=s[8]*1.01):
            fail("ill-conditioned or ambiguous projective control points")
        hn=vt[-1].reshape(3,3)
    h=np.linalg.inv(ty)@hn@tx
    if abs(h[2,2])<1e-12:
        fail("projective singularity at scan origin")
    h/=h[2,2]
    if not np.isfinite(h).all() or abs(np.linalg.det(hn))<1e-12:
        fail("singular scan transform")
    # Denominator is affine in pixel coordinates; same positive sign at all
    # rectangle corners guarantees no horizon within the scan.
    corners=np.array([[0,0],[scan.width,0],[scan.width,scan.height],[0,scan.height]],dtype=float)
    denom=np.column_stack([corners,np.ones(4)])@h[2]
    if np.min(denom)<=1e-8:
        fail("projective horizon or near singularity within scan")
    extent=apply_matrix(h,corners)
    if np.any(np.abs(extent[:,0])>180) or np.any(np.abs(extent[:,1])>90) or np.ptp(extent[:,0])>=180:
        fail("scan fit exceeds supported regional CRS84 domain")
    inv=np.linalg.inv(h)
    rows=[]
    for c in scan.controls:
        predicted=apply_matrix(h,[c.pixel])[0]
        inverse=apply_matrix(inv,[c.lonlat])[0]
        _,_,dist=GEOD.inv(*predicted,*c.lonlat)
        if not math.isfinite(dist):
            fail("nonfinite georeferencing residual")
        rows.append({"control_id":c.id,"holdout":c.holdout,"predicted_lonlat":predicted.tolist(),
                     "error_metres":float(dist),"inverse_pixel_error":float(np.linalg.norm(inverse-c.pixel)),
                     "source_ids":c.source_ids})
    def summary(holdout):
        r=[v for v in rows if v["holdout"]==holdout]
        return {"count":len(r),"rmse_metres":math.sqrt(sum(v["error_metres"]**2 for v in r)/len(r)) if r else None,
                "max_metres":max((v["error_metres"] for v in r),default=None),
                "rmse_pixels":math.sqrt(sum(v["inverse_pixel_error"]**2 for v in r)/len(r)) if r else None}
    return {"method":scan.method,"matrix":h.tolist(),"condition_number":condition,
            "fit":summary(False),"holdout":summary(True),"residuals":rows,
            "domain":"regional CRS84 degree plane; raw pixel coordinates",
            "qualification":"approximate; residuals are control-point agreement, not independent map accuracy"}

class PixelRegion(StrictModel):
    id:Slug
    scan_id:Slug
    title:str=Field(min_length=1,max_length=200)
    rings:list[list[list[Number]]]=Field(min_length=1,max_length=100)
    notes:str=Field(default="",max_length=2000)

    @model_validator(mode="after")
    def valid(self):
        pixel_polygon(self.rings)
        return self

def pixel_polygon(rings):
    if sum(map(len,rings))>20000:
        fail("digitized region vertex budget exceeded")
    for ring in rings:
        if len(ring)<4 or ring[0]!=ring[-1] or any(len(v)!=2 or not all(math.isfinite(x) for x in v) for v in ring):
            fail("pixel polygon rings require finite closed positions")
    poly=Polygon(rings[0],rings[1:])
    if poly.is_empty or not poly.is_valid or poly.area<=0:
        fail("invalid digitized polygon: "+explain_validity(poly))
    return poly

def region_geometry(region,scan,report=None):
    if region.scan_id!=scan.id:
        fail("digitized region references a different scan")
    for ring in region.rings:
        if any(not (0<=x<=scan.width and 0<=y<=scan.height) for x,y in ring):
            fail("digitized vertex outside raw scan")
    matrix=np.array((report if report is not None else fit_scan(scan))["matrix"])
    raw={"type":"Polygon","coordinates":[apply_matrix(matrix,ring).tolist() for ring in region.rings]}
    geometry(raw)
    return raw

def snap_rings(rings,others,tolerance):
    if not math.isfinite(tolerance) or not 0<=tolerance<=50:
        fail("snapping tolerance outside 0–50 raw pixels")
    if tolerance==0:
        return rings
    from shapely.geometry import Point,box
    vertices=[(float(x),float(y)) for r in sorted(others,key=lambda x:x.id) for ring in r.rings for x,y in ring[:-1]]
    if not vertices:
        return rings
    index=STRtree([Point(*v) for v in vertices])
    out=[]
    for ring in rings:
        if len(ring)<4 or ring[0]!=ring[-1]:
            fail("close ring before snapping")
        result=[]
        for x,y in ring[:-1]:
            candidates=index.query(box(x-tolerance,y-tolerance,x+tolerance,y+tolerance))
            best=min(((math.hypot(vertices[int(i)][0]-x,vertices[int(i)][1]-y),int(i)) for i in candidates),default=None)
            result.append(list(vertices[best[1]]) if best and best[0]<=tolerance else [x,y])
        out.append(result+[list(result[0])])
    pixel_polygon(out)
    return out

def overlap_warnings(regions):
    groups={}
    for r in regions:
        groups.setdefault(r.scan_id,[]).append(r)
    warnings=[]
    for scan_id,items in sorted(groups.items()):
        items=sorted(items,key=lambda r:r.id)
        polys=[pixel_polygon(r.rings) for r in items]
        idx=STRtree(polys)
        for i,p in enumerate(polys):
            for j in sorted(map(int,idx.query(p,predicate="intersects"))):
                if j<=i:
                    continue
                area=float(p.intersection(polys[j]).area)
                if area>0:
                    warnings.append({"scan_id":scan_id,"regions":[items[i].id,items[j].id],"overlap_pixel2":area,
                                     "warning":"overlap retained; may represent distinct source interpretations"})
                    if len(warnings)>=10000:
                        fail("digitized overlap report exceeds budget")
    return warnings
