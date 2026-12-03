"""Strict bounded TopoJSON to native CRS84 GeoJSON; no network."""
from __future__ import annotations
import math
from .project import MAX_FEATURES, MAX_VERTICES, fail
from .geo import geometry

def decode_topology(doc, object_name):
    if not isinstance(doc,dict) or doc.get("type")!="Topology":
        fail("expected TopoJSON Topology")
    if doc.get("crs") not in (None,{"type":"name","properties":{"name":"urn:ogc:def:crs:OGC:1.3:CRS84"}}):
        fail("unsupported TopoJSON CRS")
    objects=doc.get("objects")
    if not isinstance(objects,dict) or object_name not in objects:
        fail("select an existing TopoJSON object")
    transform=doc.get("transform")
    scale=translate=None
    def pair(value,integer=False):
        if not isinstance(value,list) or len(value)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) or (integer and type(v) is not int) for v in value):
            fail("invalid TopoJSON coordinate")
        return value
    if transform is not None:
        if not isinstance(transform,dict) or set(transform)!={"scale","translate"}:
            fail("invalid TopoJSON transform")
        scale=pair(transform["scale"]);translate=pair(transform["translate"])
        if any(v<=0 for v in scale):
            fail("TopoJSON scale must be positive")
    def absolute(p):
        p=pair(p,scale is not None)
        return [p[i]*scale[i]+translate[i] for i in range(2)] if scale is not None else list(p)
    raw=doc.get("arcs")
    if not isinstance(raw,list) or len(raw)>MAX_VERTICES:
        fail("invalid TopoJSON arc inventory")
    arcs=[];count=0
    for arc in raw:
        if not isinstance(arc,list) or len(arc)<2:
            fail("TopoJSON arc needs two positions")
        count+=len(arc)
        if count>MAX_VERTICES:
            fail("TopoJSON source vertex budget exceeded")
        x=y=0;decoded=[]
        for p in arc:
            a,b=pair(p,scale is not None)
            if scale is not None:
                x+=a;y+=b
                decoded.append(absolute([x,y]))
            else:
                decoded.append([a,b])
        arcs.append(decoded)
    expanded=0
    def chain(refs):
        nonlocal expanded
        if not isinstance(refs,list) or not refs:
            fail("empty TopoJSON arc sequence")
        result=[]
        for i in refs:
            if type(i) is not int:
                fail("TopoJSON arc index must be integer")
            idx=i if i>=0 else ~i
            if idx<0 or idx>=len(arcs):
                fail("TopoJSON arc index outside inventory")
            arc=arcs[idx] if i>=0 else arcs[idx][::-1]
            if result and result[-1]!=arc[0]:
                fail("TopoJSON arcs do not join")
            expanded+=len(arc)
            if expanded>MAX_VERTICES:
                fail("TopoJSON expanded vertex budget exceeded")
            result.extend(arc[1:] if result else arc)
        return result
    def many(value,fn):
        if not isinstance(value,list) or not value:
            fail("invalid TopoJSON geometry grouping")
        return [fn(x) for x in value]
    features=[];ids=set()
    def visit(g,depth=0):
        nonlocal expanded
        if depth>16 or not isinstance(g,dict):
            fail("invalid TopoJSON geometry")
        kind=g.get("type")
        if kind=="GeometryCollection":
            children=g.get("geometries")
            if not isinstance(children,list):
                fail("invalid TopoJSON collection")
            for child in children:
                visit(child,depth+1)
            return
        if len(features)>=MAX_FEATURES:
            fail("TopoJSON feature limit exceeded")
        a=g.get("arcs")
        if kind=="Point":
            coords=absolute(g.get("coordinates"));expanded+=1
        elif kind=="MultiPoint":
            coords=many(g.get("coordinates"),absolute);expanded+=len(coords)
        elif kind=="LineString":
            coords=chain(a)
        elif kind in ("MultiLineString","Polygon"):
            coords=many(a,chain)
        elif kind=="MultiPolygon":
            coords=many(a,lambda p:many(p,chain))
        else:
            fail("unsupported TopoJSON geometry type")
        if expanded>MAX_VERTICES:
            fail("TopoJSON expanded vertex budget exceeded")
        fid=g.get("id",f"{object_name}-{len(features)}")
        if type(fid) not in (int,str) or str(fid) in ids:
            fail("invalid or duplicate TopoJSON feature ID")
        ids.add(str(fid))
        props=g.get("properties",{})
        if not isinstance(props,dict):
            fail("TopoJSON properties must be an object")
        native={"type":kind,"coordinates":coords}
        geometry(native) # validates all coordinates, ring closure and holes
        features.append({"type":"Feature","id":str(fid),"properties":props,"geometry":native})
    visit(objects[object_name])
    if not features:
        fail("TopoJSON object has no features")
    return {"type":"FeatureCollection","features":features}
