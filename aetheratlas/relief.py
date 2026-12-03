"""Bounded orthographic 2.5D terrain triangle rasterization with a depth buffer.

Input heights are metres in a declared projected metric grid. NoData
triangles are absent, never sea level. Camera angles, near/far distances,
and vertical exaggeration are explicit visual parameters.
"""
from __future__ import annotations
import math
import numpy as np
from .project import fail
from .terrain import hillshade,colorize

MAX_GRID=129
MAX_RASTER=1600
MAX_WORK=40_000_000

def camera_basis(azimuth,elevation):
    """Right/up/front camera basis, positive world elevation projects upward."""
    a,e=map(math.radians,(azimuth,elevation))
    front=np.array([math.sin(a)*math.cos(e),math.cos(a)*math.cos(e),math.sin(e)])
    # Observer north of the grid looks south: screen right is west.
    right=np.array([-math.cos(a),math.sin(a),0.])
    up=np.cross(front,right)
    return np.stack([right,up,front])

def relief(z,dx,dy,width,height,*,azimuth=315.,elevation=35.,exaggeration=1.,near=0.,far=10.,zoom=1.):
    z=np.asarray(z,dtype=np.float64)
    if z.ndim!=2 or min(z.shape)<2 or max(z.shape)>MAX_GRID:
        fail("relief mesh must have 2–129 samples per axis")
    if type(width) is not int or type(height) is not int or min(width,height)<64 or max(width,height)>MAX_RASTER:
        fail("relief raster must have 64–1600 pixels per axis")
    if not all(math.isfinite(v) for v in (dx,dy,azimuth,elevation,exaggeration,near,far,zoom)) or not (dx>0 and dy>0 and 0<=azimuth<360 and 5<=elevation<=90 and 0<=exaggeration<=20 and -10<=near<far<=20 and .25<=zoom<=4):
        fail("invalid relief camera/grid parameters")
    if np.isinf(z).any() or np.any(np.abs(z[np.isfinite(z)])>1e7):fail("invalid terrain heights")
    rows,cols=z.shape
    valid=np.isfinite(z)
    rgba=np.zeros((height,width,4),dtype=np.uint8)
    depth=np.full((height,width),np.inf)
    if not valid.any():return rgba,depth,{"triangles":0,"valid_samples":0,"exaggeration":exaggeration,"work":0}
    # One physical scale in metres for both horizontal axes and elevation.
    span=max(dx*(cols-1),dy*(rows-1))
    xx,yy=np.meshgrid((np.arange(cols)-(cols-1)/2)*dx/span,((rows-1)/2-np.arange(rows))*dy/span)
    reference=float(np.min(z[valid]))
    zz=(z-reference)*exaggeration/span
    if np.max(np.abs(zz[valid]))>10:fail("exaggerated terrain exceeds normalized scene bound")
    coords=np.stack([xx,yy,zz],axis=-1)
    screen=coords@camera_basis(azimuth,elevation).T
    # Fixed scale, not auto-fit by elevation: exaggeration remains visible.
    scale=min(width,height)*.67*zoom
    sx=screen[:,:,0]*scale+width/2
    sy=height*.55-screen[:,:,1]*scale
    sd=2.-screen[:,:,2]
    shade=hillshade(z*exaggeration,dx,dy,azimuth=315.,elevation=45.)
    colors=colorize(z,shade)
    work=0;triangles=0
    for j in range(rows-1):
        for i in range(cols-1):
            for ids in (((j,i),(j+1,i),(j,i+1)),((j,i+1),(j+1,i),(j+1,i+1))):
                if not all(valid[k] for k in ids):continue
                a,b,c=np.array([(sx[k],sy[k],sd[k]) for k in ids])
                x0=max(0,math.floor(min(a[0],b[0],c[0])));x1=min(width,math.ceil(max(a[0],b[0],c[0])))
                y0=max(0,math.floor(min(a[1],b[1],c[1])));y1=min(height,math.ceil(max(a[1],b[1],c[1])))
                if x0>=x1 or y0>=y1:continue
                denom=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
                if abs(denom)<1e-12:continue
                work+=(x1-x0)*(y1-y0)
                if work>MAX_WORK:fail("relief raster work cap; reduce grid, zoom or resolution")
                x,y=np.meshgrid(np.arange(x0,x1)+.5,np.arange(y0,y1)+.5)
                u=((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1]))/denom
                v=((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1]))/denom
                w=1-u-v
                d=u*a[2]+v*b[2]+w*c[2]
                old=depth[y0:y1,x0:x1]
                mask=(u>=-1e-10)&(v>=-1e-10)&(w>=-1e-10)&(d>=near)&(d<=far)&(d<old)
                if not mask.any():continue
                old[mask]=d[mask]
                cs=np.array([colors[k] for k in ids],dtype=float)
                blended=u[mask,None]*cs[0]+v[mask,None]*cs[1]+w[mask,None]*cs[2]
                rgba[y0:y1,x0:x1][mask]=np.rint(np.clip(blended,0,255)).astype(np.uint8)
                triangles+=1
    return rgba,depth,{"triangles":triangles,"valid_samples":int(valid.sum()),"exaggeration":exaggeration,
        "reference_height_m":reference,"horizontal_span_m":span,"height_range_m":[reference,float(np.max(z[valid]))],
        "azimuth":azimuth,"camera_elevation":elevation,"near_normalized":near,"far_normalized":far,
        "projection":"orthographic mesh; nearest visible interpolated depth; no inferred elevation",
        "work":work,"visible_pixels":int(np.isfinite(depth).sum())}
