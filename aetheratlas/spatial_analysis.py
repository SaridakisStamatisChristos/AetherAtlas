"""Explicit vector operations. No silent CRS conversion or distance interpretation."""
from __future__ import annotations
from typing import Literal
from pydantic import Field,model_validator
from shapely.geometry import shape,mapping
from shapely.strtree import STRtree
from shapely.ops import unary_union
from .project import StrictModel,Slug,fail,canonical,MAX_VERTICES
from .geo import GEOD,geometry,ellipsoidal_area,vertex_count
import math,json

CRS=Literal["OGC:CRS84","EPSG:6933"]
MAX_PAIRS=100000
# EPSG:6933 intended latitude domain ±86 degrees; conservative x/y bounds.
XMAX=17367530.45
YMAX=7324184.56

def projected_vertex_count(v,depth=0):
    if not isinstance(v,list) or not v or depth>4:
        fail("empty, malformed or overnested projected coordinates")
    if type(v[0]) in (int,float):
        if len(v)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in v) or abs(v[0])>XMAX or abs(v[1])>YMAX:
            fail("projected position outside EPSG:6933 bounds")
        return 1
    total=0
    for child in v:
        total+=projected_vertex_count(child,depth+1)
        if total>20000: fail("projected geometry vertex limit")
    return total

def planar_shape(raw):
    if not isinstance(raw,dict) or set(raw)!={"type","coordinates"} or raw["type"] not in ("Point","MultiPoint","LineString","MultiLineString","Polygon","MultiPolygon"):
        fail("unsupported projected geometry")
    projected_vertex_count(raw["coordinates"])
    def ring(r):
        if len(r)<4 or r[0]!=r[-1]: fail("unclosed projected ring")
    if raw["type"]=="Polygon":
        for r in raw["coordinates"]: ring(r)
    if raw["type"]=="MultiPolygon":
        for p in raw["coordinates"]:
            for r in p: ring(r)
    try: g=shape(raw)
    except (ValueError,TypeError,IndexError) as exc: fail(f"invalid projected geometry: {exc}")
    if g.is_empty or not g.is_valid: fail("empty or invalid projected geometry")
    return g

class SpatialFeature(StrictModel):
    id:Slug
    geometry:dict
    source_ids:list[Slug]=Field(min_length=1,max_length=100)

class VectorSet(StrictModel):
    crs:CRS
    features:list[SpatialFeature]=Field(max_length=10000)
    @model_validator(mode="after")
    def valid(self):
        if len({f.id for f in self.features})!=len(self.features): fail("duplicate spatial feature ID")
        total=0
        for f in self.features:
            if not isinstance(f.geometry.get("coordinates"),list): fail("geometry coordinates required")
            total+=(vertex_count(f.geometry["coordinates"]) if self.crs=="OGC:CRS84" else projected_vertex_count(f.geometry["coordinates"]))
            if total>MAX_VERTICES: fail("vector vertex budget")
            self.shape(f)
        return self
    def shape(self,f):
        return geometry(f.geometry) if self.crs=="OGC:CRS84" else planar_shape(f.geometry)

def measure(dataset):
    rows=[]
    for f in dataset.features:
        g=dataset.shape(f)
        if dataset.crs=="OGC:CRS84":
            area=ellipsoidal_area(f.geometry) if g.geom_type in ("Polygon","MultiPolygon") else 0.
            length=float(GEOD.geometry_length(g))
            model="WGS84 shortest geodesic segments; polygon perimeter includes holes"
            # pyproj geometry_length on polygons uses exterior only: explicitly sum holes.
            def perim(p): return GEOD.geometry_length(p.exterior)+sum(GEOD.geometry_length(r) for r in p.interiors)
            if g.geom_type=="Polygon": length=float(perim(g))
            elif g.geom_type=="MultiPolygon": length=float(sum(perim(p) for p in g.geoms))
        else:
            area=float(g.area);length=float(g.length);model="EPSG:6933 projected plane; length is not geodesic"
        if not all(math.isfinite(x) for x in (area,length)): fail("nonfinite measure")
        rows.append({"id":f.id,"area_m2":area,"length_m":length,"source_ids":f.source_ids})
    return {"crs":dataset.crs,"model":model if rows else ("WGS84 ellipsoid" if dataset.crs=="OGC:CRS84" else "EPSG:6933 projected plane"),"rows":rows}

def spatial_join(left,right,predicate="intersects"):
    if left.crs!=right.crs: fail("CRS mismatch; explicitly reproject inputs first")
    if left.crs!="EPSG:6933": fail("topology/nearest requires explicit EPSG:6933 planar inputs")
    if predicate not in ("intersects","contains","covers","within","touches","nearest","intersection"): fail("unknown spatial predicate")
    ls=[left.shape(f) for f in left.features];rs=[right.shape(f) for f in right.features]
    tree=STRtree(rs);rows=[];unmatched=[]
    for f,g in zip(left.features,ls):
        if not rs: unmatched.append(f.id);continue
        if predicate=="nearest":
            indices,distances=tree.query_nearest(g,all_matches=True,return_distance=True)
            pairs=sorted(zip(map(int,indices),map(float,distances)))
        else:
            pairs=[(j,None) for j in sorted(map(int,tree.query(g,predicate="intersects" if predicate=="intersection" else predicate)))]
        if not pairs: unmatched.append(f.id)
        for j,d in pairs:
            row={"left":f.id,"right":right.features[j].id,"source_ids":sorted(set(f.source_ids+right.features[j].source_ids))}
            if d is not None: row["distance_m"]=d
            if predicate=="intersection":
                common=g.intersection(rs[j])
                row.update(geometry=json.loads(canonical(mapping(common))),area_m2=float(common.area),length_m=float(common.length))
            rows.append(row)
            if len(rows)>MAX_PAIRS: fail("spatial relation budget exceeded; narrow selection")
    return {"crs":left.crs,"predicate":predicate,"model":"EPSG:6933 planar topology and distance, equal-area projected area; GEOS double precision, no snapping","pairs":rows,"unmatched_left":unmatched}
