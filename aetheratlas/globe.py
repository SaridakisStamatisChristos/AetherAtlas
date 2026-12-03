"""CPU spherical orthographic globe; geographic data never inferred.

Land is sampled at inverse-projected pixel centres against the pinned
source polygons. Rasterized sphere is an explicitly labelled SVG layer.
Routes are sampled spherical minor arcs; visibility is clipped at z=0.
"""
from __future__ import annotations
from functools import lru_cache
import base64
import io
import math
import numpy as np
from PIL import Image
from shapely import contains_xy, prepare
from shapely.ops import unary_union
from .geo import load_features,seam_parts,AUTHALIC_RADIUS
from .project import ASSETS,check_assets,fail,position
from .render import element,circle,path,coords_path

def basis(lon,lat,roll=0.):
    position([lon,lat])
    if not math.isfinite(roll): fail("nonfinite globe roll")
    l,p,r=map(math.radians,(lon,lat,roll))
    front=np.array([math.cos(p)*math.cos(l),math.cos(p)*math.sin(l),math.sin(p)])
    east=np.array([-math.sin(l),math.cos(l),0.])
    north=np.cross(front,east)
    return np.stack([east*math.cos(r)+north*math.sin(r),north*math.cos(r)-east*math.sin(r),front])

def unit(lon,lat):
    l,p=np.radians(lon),np.radians(lat)
    return np.stack([np.cos(p)*np.cos(l),np.cos(p)*np.sin(l),np.sin(p)],axis=-1)

def project(lon,lat,camera):
    return unit(lon,lat)@camera.T

def inverse(x,y,camera):
    x,y=np.broadcast_arrays(np.asarray(x,dtype=float),np.asarray(y,dtype=float))
    d=1-x*x-y*y
    if np.any(d < -1e-12): fail("outside spherical globe")
    world=np.stack([x,y,np.sqrt(np.maximum(0,d))],axis=-1)@camera
    return np.degrees(np.arctan2(world[...,1],world[...,0])),np.degrees(np.arcsin(np.clip(world[...,2],-1,1)))

def arc(a,b,step_degrees=.5):
    position(list(a));position(list(b))
    u,v=unit(*a),unit(*b)
    angle=math.acos(float(np.clip(u@v,-1,1)))
    if angle>math.pi-1e-8: fail("antipodal spherical route needs waypoint")
    if angle<1e-10: return np.stack([u,v])
    t=np.linspace(0,1,max(2,math.ceil(math.degrees(angle)/step_degrees)+1))
    return (np.sin((1-t)*angle)[:,None]*u+np.sin(t*angle)[:,None]*v)/math.sin(angle)

def visible_runs(points):
    """Clip densely sampled unit-sphere arcs at exact normalized limb crossing."""
    result=[];run=[]
    for a,b in zip(points[:-1],points[1:]):
        va,vb=a[2]>=0,b[2]>=0
        if va and not run: run.append(a[:2])
        if va!=vb:
            t=a[2]/(a[2]-b[2])
            q=a+t*(b-a);q=q/np.linalg.norm(q)
            if va:
                run.append(q[:2]);result.append(np.asarray(run));run=[]
            else: run=[q[:2]]
        if vb: run.append(b[:2])
    if len(run)>1: result.append(np.asarray(run))
    return [r for r in result if len(r)>1]

@lru_cache(maxsize=1)
def land():
    check_assets()
    features,_=load_features(ASSETS/"land.geojson",bundled=True)
    shape=unary_union([p for f in features.values() for p in seam_parts(f.geometry)])
    prepare(shape)
    return shape

def png_uri(rgba):
    stream=io.BytesIO()
    Image.fromarray(rgba).save(stream,format="PNG")
    return "data:image/png;base64,"+base64.b64encode(stream.getvalue()).decode("ascii")

def sphere_image(size,camera):
    if type(size) is not int or not 64<=size<=1600: fail("globe raster size outside 64–1600")
    axis=(np.arange(size,dtype=float)+.5)*2/size-1
    rgba=np.zeros((size,size,4),dtype=np.uint8)
    ocean=np.array([24,67,92]);earth=np.array([163,165,116])
    shape=land()
    # Row tiles bound scratch memory independently of full raster dimensions.
    for start in range(0,size,128):
        stop=min(size,start+128)
        x,y=np.meshgrid(axis,-axis[start:stop])
        rr=x*x+y*y;valid=rr<=1
        xv,yv=x[valid],y[valid];z=np.sqrt(np.maximum(0,1-rr[valid]))
        lon,lat=inverse(xv,yv,camera)
        is_land=contains_xy(shape,lon,lat)
        light=np.clip(-.38*xv+.45*yv+.81*z,0,1)
        base=np.where(is_land[:,None],earth,ocean)
        rgb=base*(.53+.47*light[:,None])+np.array([6,14,20])*(1-z[:,None])**3
        tile=rgba[start:stop]
        tile[valid,:3]=np.rint(np.clip(rgb,0,255)).astype(np.uint8)
        tile[valid,3]=255
    return rgba

def globe_elements(cx,cy,r,lon,lat,roll=0.,*,routes=(),markers=(),resolution=720):
    camera=basis(lon,lat,roll)
    e=[]
    for i in range(10,0,-1):
        e.append(circle(cx,cy,r+i*1.1,"none","#41799c",1.3,opacity=str(round(.025+.012*(10-i),3))))
    e.append(element("image",x=cx-r,y=cy-r,width=2*r,height=2*r,**{"xlink:href":png_uri(sphere_image(resolution,camera))}))
    def lines(points,color,sw):
        for run in visible_runs(points@camera.T):
            e.append(path(coords_path([(cx+r*x,cy-r*y) for x,y in run]),stroke=color,sw=sw))
    for l in range(-180,180,30):
        p=np.linspace(-90,90,361)
        lines(unit(np.full_like(p,l),p),"#7590a0",.45)
    for p in range(-60,61,30):
        l=np.linspace(-180,180,721)
        lines(unit(l,np.full_like(l,p)),"#7590a0",.45)
    for route in routes:
        for a,b in zip(route,route[1:]):
            lines(arc(a,b),"#f3c779",2.4)
    seen=[]
    for marker in markers:
        x,y,z=project(*marker["coordinates"],camera)
        if z>=0: seen.append((float(z),marker,float(x),float(y)))
    # Nearer markers paint last, independent of input order.
    from .render import text
    for z,m,x,y in sorted(seen,key=lambda v:(v[0],v[1]["id"])):
        px,py=cx+r*x,cy-r*y
        e.append(circle(px,py,4.5,"#f8e6bf","#1a3040",1.2))
        if m.get("label") and z>.12:
            e.append(text(px+8,py-5,m["label"][:24],12,"#f8e6bf"))
    e.append(circle(cx,cy,r,"none","#8db4c6",1))
    return e,{"model":"authalic sphere","radius_m":AUTHALIC_RADIUS,"center":[lon,lat],"roll":roll,
              "visible_markers":[v[1]["id"] for v in sorted(seen,key=lambda v:(v[0],v[1]["id"]))],
              "raster_resolution":resolution,"route_model":"spherical minor arcs; schematic, not navigation"}
