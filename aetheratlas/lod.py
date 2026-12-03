"""Conservative projected LOD. Exact mode is always the default."""
import math
from shapely import coverage_is_valid,coverage_simplify,hausdorff_distance
from shapely.ops import unary_union
from shapely.strtree import STRtree
from .project import fail

def polygon_signature(g):
    if g.geom_type=="Polygon":
        return (1,len(g.interiors))
    if g.geom_type=="MultiPolygon":
        return (len(g.geoms),sum(len(p.interiors) for p in g.geoms))
    return None

def bounded_candidate(original,candidate,tolerance):
    if candidate.is_empty or not candidate.is_valid or candidate.geom_type!=original.geom_type:
        return False
    if polygon_signature(original)!=polygon_signature(candidate):
        return False
    return float(hausdorff_distance(original.boundary,candidate.boundary,densify=.25))<=tolerance

def generalize(rows,tolerance,partition=False):
    """Preserve original row ordering, using exact fallback on any failed gate."""
    if not math.isfinite(tolerance) or tolerance<0:
        fail("invalid LOD tolerance")
    if tolerance==0:
        return rows
    polys=[(i,j,g) for i,(_,_,gs) in enumerate(rows) for j,g in enumerate(gs) if g.geom_type=="Polygon"]
    replacements={}
    if partition and polys:
        old=[g for _,_,g in polys]
        if coverage_is_valid(old):
            new=list(coverage_simplify(old,tolerance,simplify_boundary=False))
            if len(new)==len(old) and coverage_is_valid(new) and unary_union(old).equals(unary_union(new)) and all(bounded_candidate(a,b,tolerance) for a,b in zip(old,new)):
                replacements.update({(i,j):g for (i,j,_),g in zip(polys,new)})
    elif polys:
        # Only isolated polygons may simplify independently; adjacent or
        # overlapping polygons stay exact. Lines and points are never reduced.
        old=[g for _,_,g in polys]
        index=STRtree(old)
        for k,(i,j,g) in enumerate(polys):
            a,c,d,e=g.bounds
            from shapely.geometry import box
            nearby=index.query(box(a-2*tolerance,c-2*tolerance,d+2*tolerance,e+2*tolerance))
            if any(int(v)!=k for v in nearby):
                continue
            candidate=g.simplify(tolerance,preserve_topology=True)
            if bounded_candidate(g,candidate,tolerance):
                replacements[(i,j)]=candidate
    return tuple((fid,label,tuple(replacements.get((i,j),g) for j,g in enumerate(gs))) for i,(fid,label,gs) in enumerate(rows))

def lod_bucket(pixels,scale):
    if not math.isfinite(pixels) or not 0<=pixels<=2 or not math.isfinite(scale) or scale<=0:
        fail("LOD requires 0–2 pixels and positive finite camera scale")
    if pixels==0:
        return 0.
    raw=pixels/scale
    if not math.isfinite(raw) or raw<=0:
        fail("LOD projected tolerance outside numeric range")
    return 2.**math.floor(math.log2(raw))

class SpatialRows:
    def __init__(self,rows):
        self.items=tuple((fid,label,g) for fid,label,gs in rows for g in gs)
        self.index=STRtree([g for _,_,g in self.items])
        from shapely import get_num_coordinates
        self.weight=sum(int(get_num_coordinates(g)) for _,_,g in self.items)
    def query(self,bounds):
        from shapely.geometry import box
        return tuple(self.items[int(i)] for i in sorted(self.index.query(box(*bounds))))
