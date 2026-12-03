"""CRS84 normalization, GEOS seam clipping, PROJ and ellipsoidal routes."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from functools import lru_cache

from pyproj import Geod, Transformer, network
from shapely import affinity, make_valid, coverage_is_valid
from shapely.geometry import Point, MultiPoint, LineString, MultiLineString, Polygon, MultiPolygon, box
from shapely.ops import transform, unary_union
from shapely.geometry.polygon import orient
from shapely.validation import explain_validity

from .project import AtlasError, MAX_DATA, MAX_FEATURES, MAX_VERTICES, fail, local_path, read_json, git_blob, sha, canonical

network.set_network_enabled(False)
GEOD = Geod(ellps="WGS84")
CUTOFF = 85.05112878
CRS = {"equirectangular": 4087, "mercator": 3857, "equal-earth": 8857}


def coordinate(p):
    if not isinstance(p, list) or len(p) != 2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in p):
        fail("GeoJSON positions must be finite 2D numeric arrays; altitude not supported")
    if not -180 <= p[0] <= 180 or not -90 <= p[1] <= 90:
        fail("GeoJSON coordinate outside CRS84 domain")
    return tuple(p)


def unwrap(coords):
    if not isinstance(coords,list):
        fail("line or ring coordinates must be an array")
    points = [coordinate(p) for p in coords]
    if len(points)<2:
        fail("line or ring requires at least two positions")
    output = [points[0]]
    offset = 0
    for (x,y), (prev,prev_y) in zip(points[1:],points):
        dx = x-prev
        # Explicit pole edge joins the two cut sides of the world.
        if not (abs(dx)==360 and abs(y)==90 and y==prev_y):
            if abs(dx)==180:
                fail("ambiguous 180 degree edge; insert an explicit waypoint")
            if dx>180:
                offset-=360
            elif dx<-180:
                offset+=360
        output.append((x+offset,y))
    return output


def ring(coords):
    if not isinstance(coords,list) or len(coords) < 4 or coords[0] != coords[-1]:
        fail("unclosed or undersized polygon ring")
    p = unwrap(coords)
    if len(set(p[:-1])) < 3 or abs(p[0][0]-p[-1][0]) > 1e-8:
        fail("ambiguous winding/pole enclosure or degenerate ring")
    p[-1] = p[0]
    return p


def polygon(coords):
    if not isinstance(coords,list) or not coords:
        fail("empty or malformed polygon")
    exterior = ring(coords[0])
    center = (min(p[0] for p in exterior)+max(p[0] for p in exterior))/2
    holes = []
    for raw in coords[1:]:
        h = ring(raw)
        c = (min(p[0] for p in h)+max(p[0] for p in h))/2
        k = round((center-c)/360)
        holes.append([(x+k*360,y) for x,y in h])
    return Polygon(exterior,holes)


def geometry(raw, *, repair_record=None):
    if not isinstance(raw,dict) or "coordinates" not in raw:
        fail("unsupported or missing GeoJSON geometry")
    kind, c = raw.get("type"),raw["coordinates"]
    if not isinstance(c,list) or not c:
        fail("empty or malformed coordinate array")
    if kind == "Point":
        g = Point(coordinate(c))
    elif kind == "MultiPoint":
        g = MultiPoint([coordinate(p) for p in c])
    elif kind == "LineString":
        g = LineString(unwrap(c))
    elif kind == "MultiLineString":
        g = MultiLineString([unwrap(p) for p in c])
    elif kind == "Polygon":
        g = polygon(c)
    elif kind == "MultiPolygon":
        g = MultiPolygon([polygon(p) for p in c])
    else:
        fail(f"unsupported geometry type {kind!r}")
    if g.is_empty:
        fail("empty geometry")
    if not g.is_valid:
        reason=explain_validity(g)
        if repair_record is None or g.geom_type not in ("Polygon","MultiPolygon"):
            fail(f"invalid geometry: {reason}")
        # Narrow, explicit source-specific repair for the immutable Natural Earth land pack.
        # Zero-area spike remnants may be removed; polygonal area/components must survive.
        before=g.area
        repaired=make_valid(g)
        polys=[p for p in parts(repaired) if p.geom_type=="Polygon"]
        discarded=[p.geom_type for p in parts(repaired) if p.geom_type!="Polygon"]
        new=polys[0] if len(polys)==1 else MultiPolygon(polys)
        delta=new.area-before
        if new.is_empty or not new.is_valid or abs(delta)>max(1e-8,abs(before)*1e-10):
            fail(f"pinned basemap repair would materially change planar QA area: {reason}")
        repair_record.update({"reason":reason,"before_sha256":sha(canonical(raw)),
                              "after_wkb_sha256":sha(new.wkb),"planar_degree2_area_delta":delta,
                              "polygon_components":len(polys),"discarded_zero_area_components":discarded,
                              "valid_after":True,"method":"GEOS make_valid, polygonal components only"})
        g=new
    return g


def parts(g):
    if g.is_empty:
        return
    if hasattr(g,"geoms"):
        for child in g.geoms:
            yield from parts(child)
    else:
        yield g


def seam_parts(g, meridian=0, cutoff=90):
    """Translate periodic components and retain dimension-preserving intersections."""
    clip = box(-180,-cutoff,180,cutoff)
    for part in parts(g):
        shifted = affinity.translate(part,xoff=-meridian)
        lo,_,hi,_ = shifted.bounds
        if part.geom_type=="Point":
            x=(shifted.x+180)%360-180
            if abs(shifted.y)<=cutoff:
                yield Point(x,shifted.y)
            continue
        for k in range(math.ceil((-180-hi)/360),math.floor((180-lo)/360)+1):
            candidate = affinity.translate(shifted,xoff=k*360)
            for piece in parts(candidate.intersection(clip)):
                if piece.geom_type == part.geom_type:
                    yield piece


@lru_cache(maxsize=6)
def transformers(kind):
    if kind not in CRS:
        fail(f"unknown projection {kind}")
    return (Transformer.from_crs(4326,CRS[kind],always_xy=True,force_over=True),
            Transformer.from_crs(CRS[kind],4326,always_xy=True,force_over=True))


def project_xy(lon,lat,kind,meridian=0):
    x = lon-meridian
    if not -180 <= x <= 180 or not -90 <= lat <= 90:
        fail("projection coordinate outside selected domain")
    if kind == "mercator" and abs(lat)>CUTOFF:
        fail("Mercator latitude exceeds cutoff")
    return transformers(kind)[0].transform(x,lat,errcheck=True)


def inverse_xy(x,y,kind,meridian=0):
    a,b = transformers(kind)[1].transform(x,y,errcheck=True)
    if not (math.isfinite(a) and math.isfinite(b) and abs(a)<=180+1e-7 and abs(b)<=90+1e-7):
        fail("inverse outside geographic domain")
    return ((a+meridian+180)%360-180,b)


def densify(coords,step=1.0):
    result=[]
    for a,b in zip(coords,coords[1:]):
        n=max(1,math.ceil(max(abs(b[0]-a[0]),abs(b[1]-a[1]))/step))
        result.extend((a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n) for i in range(n))
    if coords:
        result.append(tuple(coords[-1]))
    return result


def projected_coords(coords,proj,tolerance):
    """Bounded, symmetric adaptive sampling in projected metres.

    Test quarter/midpoint deviations against the projected chord; subdivision
    decisions are reversal-invariant, preserving identical shared edges.
    The angular ceiling also prevents missing curvature between sample points.
    """
    from math import hypot
    result=[]
    count=0
    def edge(a,b,pa,pb,depth):
        nonlocal count
        samples=[(a[0]+(b[0]-a[0])*q,a[1]+(b[1]-a[1])*q) for q in (.25,.5,.75)]
        mids=[proj(*m,errcheck=True) for m in samples]
        err=max(hypot(p[0]-(pa[0]+(pb[0]-pa[0])*q),p[1]-(pa[1]+(pb[1]-pa[1])*q))
                for p,q in zip(mids,(.25,.5,.75)))
        angular=max(abs(a[0]-b[0]),abs(a[1]-b[1]))
        if err<=tolerance and angular<=2:
            count+=1
            if count>MAX_VERTICES:
                fail("projected geometry vertex limit exceeded")
            result.append(pa)
            return
        if depth>=18:
            fail("projection densification exceeded bounded subdivision; reduce zoom")
        mid=samples[1]
        edge(a,mid,pa,mids[1],depth+1)
        edge(mid,b,mids[1],pb,depth+1)
    for a,b in zip(coords,coords[1:]):
        # A shared edge must produce identical floating-point samples in either
        # orientation, not merely mathematically equivalent subdivisions.
        start=len(result)
        if tuple(a)<=tuple(b):
            edge(a,b,proj(*a,errcheck=True),proj(*b,errcheck=True),0)
        else:
            edge(b,a,proj(*b,errcheck=True),proj(*a,errcheck=True),0)
            forward=result[start:]+[proj(*a,errcheck=True)]
            result[start:]=list(reversed(forward))[:-1]
    if coords:
        result.append(proj(*coords[-1],errcheck=True))
    return result


def project_geometry(g,kind,meridian=0,tolerance=500.0):
    if not math.isfinite(tolerance) or tolerance<=0:
        fail("invalid projection sampling tolerance")
    proj=transformers(kind)[0].transform
    for p in seam_parts(g,meridian,CUTOFF if kind=="mercator" else 90):
        if kind=="equirectangular":
            # Affine in lon/lat on each seam part; no curved edge to sample.
            out=transform(proj,p)
        elif p.geom_type=="Polygon":
            out=Polygon(projected_coords(list(p.exterior.coords),proj,tolerance),
                        [projected_coords(list(h.coords),proj,tolerance) for h in p.interiors])
        elif p.geom_type=="LineString":
            out=LineString(projected_coords(list(p.coords),proj,tolerance))
        else:
            out=transform(proj,p)
        if not out.is_valid:
            fail(f"invalid projected geometry: {explain_validity(out)}")
        yield out


@dataclass(frozen=True)
class Feature:
    id: str
    label: str
    geometry: object
    partition: bool = False


def vertex_count(coords,depth=0):
    if not isinstance(coords,list) or depth>4:
        fail("malformed or overnested coordinate array")
    if coords and isinstance(coords[0],(int,float)):
        coordinate(coords)
        return 1
    total=0
    for child in coords:
        total+=vertex_count(child,depth+1)
        if total>MAX_VERTICES:
            fail("geometry vertex limit exceeded")
    return total


def normalize_altitude(raw):
    """RFC 7946 optional altitude is ignored; retain an explicit diagnostic count."""
    count=0
    def visit(coords,depth=0):
        nonlocal count
        if not isinstance(coords,list) or depth>4:
            fail("malformed or overnested coordinate array")
        if coords and isinstance(coords[0],(int,float)):
            if len(coords)==3:
                z=coords[2]
                if type(z) not in (int,float) or not math.isfinite(z):
                    fail("GeoJSON altitude must be finite numeric")
                count+=1
                return coords[:2]
            return coords
        return [visit(c,depth+1) for c in coords]
    return {**raw,"coordinates":visit(raw.get("coordinates"))},count


def load_features(path, *, bundled=False, repairs=None):
    if path.stat().st_size>MAX_DATA:
        fail('dataset byte limit exceeded')
    if bundled and git_blob(path.read_bytes()) != '04811d72fff2701ec67587e30ad8942675b511e3':
        bundled=False
    data=read_json(path,MAX_DATA)
    if not isinstance(data,dict) or data.get("type")!="FeatureCollection" or not isinstance(data.get("features"),list):
        fail("expected GeoJSON FeatureCollection")
    crs=data.get("crs")
    if crs is not None and crs != {"type":"name","properties":{"name":"urn:ogc:def:crs:OGC:1.3:CRS84"}}:
        fail("unsupported explicit CRS; convert to CRS84 before import")
    if len(data["features"])>MAX_FEATURES:
        fail("feature limit exceeded")
    count=0
    result={}
    for i,feature in enumerate(data["features"]):
        if not isinstance(feature,dict) or feature.get("type")!="Feature":
            fail(f"feature {i}: invalid object")
        raw=feature.get("geometry")
        if not isinstance(raw,dict):
            fail(f"feature {i}: missing geometry")
        raw,ignored=normalize_altitude(raw)
        count+=vertex_count(raw.get("coordinates"))
        if count>MAX_VERTICES:
            fail("geometry vertex limit exceeded")
        fid=feature.get("id")
        if fid is None and bundled:
            fid=f"land-{i:04d}"
        if not isinstance(fid,(str,int)) or isinstance(fid,bool):
            fail(f"feature {i}: stable string/integer id required")
        fid=str(fid)
        if fid in result:
            fail(f"duplicate feature id: {fid}")
        properties=feature.get("properties") or {}
        if not isinstance(properties,dict):
            fail(f"feature {fid}: properties must be object")
        if ignored:
            message={"feature_id":fid,"warning":"Optional altitude ignored; all rendering and measurements use CRS84 2D","ignored_altitude_positions":ignored}
            if repairs is not None:
                repairs.append(message)
            else:
                import warnings
                warnings.warn(f"{fid}: {message['warning']} ({ignored} positions)",UserWarning,stacklevel=2)
        record={} if bundled else None
        geom=geometry(raw,repair_record=record)
        if record and repairs is not None:
            repairs.append(dict(record,feature_id=fid))
        result[fid]=Feature(fid,str(properties.get("name",properties.get("NAME","")))[:160],geom)
    # RFC 7946 permits foreign members. Explicit opt-in; incomplete ordinary
    # source datasets are not falsely held to a complete partition contract.
    declaration=data.get("atlas_topology")
    if declaration is not None:
        if not isinstance(declaration,dict) or set(declaration)!={"type","footprint"} or declaration["type"]!="partition":
            fail("atlas_topology requires type=partition and an explicit footprint geometry")
        raw=declaration["footprint"]
        if not isinstance(raw,dict):
            fail("partition footprint must be a GeoJSON geometry")
        count+=vertex_count(raw.get("coordinates"))
        if count>MAX_VERTICES:
            fail("partition footprint exceeds vertex budget")
        footprint=geometry(raw)
        if footprint.geom_type not in ("Polygon","MultiPolygon"):
            fail("partition footprint must be polygonal")
        if not result or any(f.geometry.geom_type not in ("Polygon","MultiPolygon") for f in result.values()):
            fail("declared partition requires polygon features")
        cells=[piece for f in result.values() for piece in seam_parts(f.geometry)]
        if not cells or not coverage_is_valid(cells):
            fail("declared partition has overlapping or nonmatching shared edges")
        target=unary_union(list(seam_parts(footprint)))
        if not unary_union(cells).equals(target):
            fail("declared partition has gaps or geometry outside its footprint")
        result={fid:replace(f,partition=True) for fid,f in result.items()}
    return result,count


def ellipsoidal_area(raw):
    """Unsigned WGS84 geodesic polygon area in m², including holes.

    Each component must be a valid, non-polar polygon spanning <180° in its
    unwrapped longitude domain. This deliberately rejects ambiguous large
    regions rather than returning a signed complement.
    """
    g=geometry(raw)
    if g.geom_type not in ("Polygon","MultiPolygon"):
        fail("ellipsoidal area requires polygon geometry")
    total=0.
    for p in parts(g):
        west,south,east,north=p.bounds
        if east-west>=180 or south<=-90 or north>=90:
            fail("ellipsoidal area of large or pole-touching polygon requires an explicit smaller partition")
        value,_=GEOD.geometry_area_perimeter(orient(p,sign=1.0))
        if not math.isfinite(value) or value<0:
            fail("unsupported signed ellipsoidal area")
        total+=value
    return total


def datasets_for(root,project,repairs=None):
    data={}
    total=0
    for d in project.datasets:
        fs,n=load_features(local_path(root,d.path),bundled=d.id=="base" and d.role=="modern-basemap",repairs=repairs)
        data[d.id]=fs
        total+=n
        if total>MAX_VERTICES or sum(map(len,data.values()))>MAX_FEATURES:
            fail("project geometry resource limit exceeded")
    for s in project.scenes:
        for l in s.layers:
            for v in l.versions:
                if v.feature_id not in data[v.dataset]:
                    fail(f"missing historical feature {v.feature_id}")
                if data[v.dataset][v.feature_id].geometry.geom_type not in ("Polygon","MultiPolygon"):
                    fail("historical territory or claim requires polygonal geometry")
            if l.type=="choropleth" and any(v.feature_id not in data[l.dataset] for v in l.values):
                fail("unmatched choropleth feature id")
    return data


@dataclass(frozen=True)
class Camera:
    cx: float
    cy: float
    scale: float
    rotation: float
    width: int
    height: int
    top: float
    bottom: float
    left: float
    right: float

    def forward(self,x,y):
        a,b=(x-self.cx)*self.scale,-(y-self.cy)*self.scale
        t=math.radians(self.rotation)
        return ((self.left+self.right)/2+a*math.cos(t)-b*math.sin(t),
                (self.top+self.bottom)/2+a*math.sin(t)+b*math.cos(t))

    def inverse(self,x,y):
        a=x-(self.left+self.right)/2
        b=y-(self.top+self.bottom)/2
        t=math.radians(self.rotation)
        return (self.cx+(a*math.cos(t)+b*math.sin(t))/self.scale,
                self.cy-(-a*math.sin(t)+b*math.cos(t))/self.scale)

    def geometry(self,g):
        t=math.radians(self.rotation)
        c,s=math.cos(t),math.sin(t)
        x,y=self.forward(0,0)
        return affinity.affine_transform(g,[self.scale*c,self.scale*s,self.scale*s,-self.scale*c,x,y])


@lru_cache(maxsize=128)
def projected_envelope(kind,meridian,extent):
    w,s,e,n=extent
    boundary=densify([(w,s),(e,s),(e,n),(w,n),(w,s)],0.5)
    # Equal Earth reaches maximal horizontal extent at the equator.
    if s<0<n:
        boundary.extend([(w,0),(e,0)])
    pts=[project_xy(x,y,kind,meridian) for x,y in boundary]
    return min(x for x,y in pts),max(x for x,y in pts),min(y for x,y in pts),max(y for x,y in pts)


def fit_camera(spec,width,height,zoom=1,rotation=0,center_lon=None,center_lat=None,projected_center=None,plate_bottom=None):
    w,s,e,n=spec.extent
    xmin,xmax,ymin,ymax=projected_envelope(spec.projection,spec.central_meridian,tuple(spec.extent))
    left,right=width*.05,width*.95
    top,bottom=height*.19,height*(plate_bottom if plate_bottom is not None else .70 if height>width else .83)
    angle=math.radians(rotation)
    spanx,spany=xmax-xmin,ymax-ymin
    rx=abs(math.cos(angle))*spanx+abs(math.sin(angle))*spany
    ry=abs(math.sin(angle))*spanx+abs(math.cos(angle))*spany
    scale=min((right-left)/rx,(bottom-top)/ry)*zoom
    cx,cy=(xmin+xmax)/2,(ymin+ymax)/2
    if center_lon is not None or center_lat is not None:
        cx,cy=project_xy(center_lon if center_lon is not None else (w+e)/2,
                         center_lat if center_lat is not None else (s+n)/2,spec.projection,spec.central_meridian)
    if projected_center is not None:
        cx,cy=projected_center
    return Camera(cx,cy,scale,rotation,width,height,top,bottom,left,right)


def route_progress(points,u,mode="geodesic",max_step_m=100000.0):
    """Length-based reveal; canonical longitudes; no invented historical route."""
    if not 0<=u<=1 or not 1<=max_step_m<=100000:
        fail("route progress or sampling step outside range")
    segs=[]
    total=0.
    for a,b in zip(points,points[1:]):
        lon,lat=a
        dx=(b[0]-lon+180)%360-180
        if abs(abs(dx)-180)<.05 and abs(lat+b[1])<.05:
            fail("antipodal route requires intermediate waypoint")
        az,_,length=GEOD.inv(*a,*b)
        if length<1e-8:
            continue
        segs.append((a,b,az,length,dx))
        total+=length
    if not segs or u==0:
        return [tuple(points[0])],total
    remaining=total*u
    out=[tuple(points[0])]
    for a,b,az,length,dx in segs:
        distance=min(remaining,length)
        if distance<=0:
            break
        count=max(1,math.ceil(distance/max_step_m))
        if len(out)+count>MAX_VERTICES:
            fail("route densification exceeds vertex cap")
        for i in range(1,count+1):
            d=distance*i/count
            if mode=="geodesic":
                x,y,_=GEOD.fwd(*a,az,d)
            else:
                x,y=a[0]+dx*d/length,a[1]+(b[1]-a[1])*d/length
            out.append(((x+180)%360-180,y))
        if distance>=length-1e-7:
            out[-1]=tuple(b)
        remaining-=distance
    return out,total
