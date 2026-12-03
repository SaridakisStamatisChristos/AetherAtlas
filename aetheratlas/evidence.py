"""User-authored historical research graph; never an automatic truth engine."""
from __future__ import annotations

from typing import Literal
from pydantic import Field,model_validator
from shapely.geometry import Point
from shapely.ops import unary_union
from .project import StrictModel,Slug,Source,Number,Status,position,fail,canonical,sha,MAX_VERTICES
from .chronology import Temporal,DateRange,describe
from .gazetteer import Place,Gazetteer,Resolution,boxes,validate_bounds
from .digitize import Scan,PixelRegion,fit_scan,region_geometry,overlap_warnings,snap_rings
from .geo import geometry,seam_parts,vertex_count

Confidence=Literal["low","medium","high","unspecified"]

class View(StrictModel):
    id:Slug
    title:str=Field(min_length=1,max_length=200)
    notes:str=Field(default="",max_length=2000)

class Node(StrictModel):
    id:Slug
    kind:Literal["event","person","group","region-version"]
    title:str=Field(min_length=1,max_length=200)
    temporal:Temporal=Field(default_factory=Temporal)
    status:Status="unknown"
    confidence:Confidence="unspecified"
    source_ids:list[Slug]=Field(default_factory=list,max_length=100)
    place_ids:list[Slug]=Field(default_factory=list,max_length=100)
    coordinates:list[Number]|None=None
    region_geometry:dict|None=None
    digitized_id:Slug|None=None
    notes:str=Field(default="",max_length=4000)
    legacy_ref:dict[str,str]|None=None

    @model_validator(mode="after")
    def valid(self):
        if self.coordinates is not None:
            position(self.coordinates)
        if self.region_geometry is not None and self.digitized_id is not None:
            fail("region has either explicit or digitized geometry, not both")
        if self.region_geometry is not None:
            if self.kind!="region-version":
                fail("only region-version nodes have region geometry")
            if vertex_count(self.region_geometry.get("coordinates"))>20000:
                fail("region geometry exceeds per-node vertex budget")
            if geometry(self.region_geometry).geom_type not in ("Polygon","MultiPolygon"):
                fail("historical region geometry must be polygonal")
        if self.digitized_id is not None and (self.kind!="region-version" or self.status not in ("approximate","disputed","illustrative","unknown")):
            fail("digitized region nodes must explicitly remain qualified")
        if self.status!="unknown" and not self.source_ids:
            fail("qualified/documented nodes require a source")
        return self

class Assertion(StrictModel):
    id:Slug
    view_id:Slug
    subject:Slug
    relation:str=Field(min_length=1,max_length=100)
    object_id:Slug|None=None
    literal:str|None=Field(default=None,max_length=1000)
    temporal:Temporal=Field(default_factory=Temporal)
    source_ids:list[Slug]=Field(default_factory=list,max_length=100)
    status:Status="unknown"
    confidence:Confidence="unspecified"
    dispute_group:Slug|None=None
    notes:str=Field(default="",max_length=4000)

    @model_validator(mode="after")
    def valid(self):
        if (self.object_id is None)==(self.literal is None):
            fail("assertion needs exactly one object node/place or literal")
        if self.literal is not None and not self.literal.strip():
            fail("assertion literal cannot be blank")
        if self.status!="unknown" and not self.source_ids:
            fail("qualified/documented assertion needs explicit sources")
        return self

class Query(StrictModel):
    date:DateRange|None=None
    bounds:list[Number]|None=None
    view_ids:list[Slug]=Field(default_factory=list,max_length=100)
    include_disjoint:bool=False

    @model_validator(mode="after")
    def valid(self):
        if self.bounds is not None:
            validate_bounds(self.bounds)
        return self

def index(items):
    result={x.id:x for x in items}
    if len(result)!=len(items):
        fail("duplicate historical research ID")
    return result

class Lab(StrictModel):
    schema_version:Literal[1]=1
    id:Slug="history-lab"
    title:str=Field(default="Historical evidence laboratory",min_length=1,max_length=200)
    coverage_note:str=Field(default="No historical coverage inferred from absent data.",max_length=4000)
    sources:list[Source]=Field(default_factory=list,max_length=1000)
    places:list[Place]=Field(default_factory=list,max_length=10000)
    nodes:list[Node]=Field(default_factory=list,max_length=10000)
    views:list[View]=Field(default_factory=list,max_length=100)
    assertions:list[Assertion]=Field(default_factory=list,max_length=20000)
    scans:list[Scan]=Field(default_factory=list,max_length=64)
    regions:list[PixelRegion]=Field(default_factory=list,max_length=1000)
    resolutions:list[Resolution]=Field(default_factory=list,max_length=2000)

    @model_validator(mode="after")
    def references(self):
        sources,places,nodes,views,assertions,scans,regions,resolutions=map(index,(self.sources,self.places,self.nodes,self.views,self.assertions,self.scans,self.regions,self.resolutions))
        if set(places)&set(nodes):
            fail("place and node IDs share one identity namespace")
        ids=set(places)|set(nodes)
        def refs(values):
            if len(values)!=len(set(values)) or not set(values)<=sources.keys():
                fail("duplicate or unknown source reference")
        alias_count=0
        for p in self.places:
            refs(p.source_ids)
            alias_count+=len(p.aliases)
            for a in p.aliases:
                refs(a.source_ids)
        if alias_count>20000:
            fail("gazetteer alias budget exceeded")
        for s in self.scans:
            refs([s.source_id])
            for c in s.controls:
                refs(c.source_ids)
        fits={}
        vertices=0
        for r in self.regions:
            if r.scan_id not in scans:
                fail("digitized region references unknown scan")
            vertices+=sum(map(len,r.rings))
            if vertices>MAX_VERTICES:
                fail("historical region vertex budget exceeded")
            if r.scan_id not in fits:
                fits[r.scan_id]=fit_scan(scans[r.scan_id])
            region_geometry(r,scans[r.scan_id],fits[r.scan_id])
        for n in self.nodes:
            refs(n.source_ids)
            if not set(n.place_ids)<=places.keys() or len(set(n.place_ids))!=len(n.place_ids):
                fail("duplicate or unknown place reference")
            if n.region_geometry is not None:
                vertices+=vertex_count(n.region_geometry.get("coordinates"))
                if vertices>MAX_VERTICES:
                    fail("historical region vertex budget exceeded")
            if n.digitized_id is not None:
                r=regions.get(n.digitized_id)
                if r is None:
                    fail("unknown digitized region reference")
                scan=scans[r.scan_id]
                required={scan.source_id}|{sid for c in scan.controls for sid in c.source_ids}
                if not required<=set(n.source_ids):
                    fail("digitized node must retain scan and control sources")
        for a in self.assertions:
            refs(a.source_ids)
            if a.subject not in ids or (a.object_id is not None and a.object_id not in ids) or a.view_id not in views:
                fail("assertion references unknown entity or view")
        # Confirmation history is immutable through normal edits. Existing
        # selections refer to captured historical candidate IDs, not inferred
        # links; a later deleted alias is surfaced in audit instead of merged.
        for r in self.resolutions:
            if r.place_id+"/"+r.alias_id not in r.candidates or len(set(r.candidates))!=len(r.candidates):
                fail("invalid gazetteer resolution record")
        return self

    def add_resolution(self,query,place_id,alias_id,candidate_sha256,rationale,id):
        rec=Gazetteer(self.places).confirm(query,place_id,alias_id,candidate_sha256,rationale,id)
        raw=self.model_dump(mode="json")
        raw["resolutions"].append(rec.model_dump(mode="json"))
        return Lab.model_validate(raw)

    def edit_region(self,raw,tolerance=0.):
        region=PixelRegion.model_validate(raw)
        others=[r for r in self.regions if r.scan_id==region.scan_id and r.id!=region.id]
        region=PixelRegion.model_validate({**region.model_dump(mode="json"),"rings":snap_rings(region.rings,others,tolerance)})
        doc=self.model_dump(mode="json")
        existing=next((i for i,r in enumerate(self.regions) if r.id==region.id),None)
        if existing is None:
            doc["regions"].append(region.model_dump(mode="json"))
        else:
            doc["regions"][existing]=region.model_dump(mode="json")
        return Lab.model_validate(doc)

class EvidenceGraph:
    def __init__(self,lab):
        self.lab=lab
        self.sources=index(lab.sources)
        self.places=index(lab.places)
        self.nodes=index(lab.nodes)
        self.views=index(lab.views)
        self.scans=index(lab.scans)
        self.regions=index(lab.regions)
        self.gazetteer=Gazetteer(lab.places)
        self._geometry={}
        self._fits={}

    def raw_region(self,node):
        if node.region_geometry is not None:
            return node.region_geometry
        if node.digitized_id is not None:
            r=self.regions[node.digitized_id]
            s=self.scans[r.scan_id]
            if s.id not in self._fits:
                self._fits[s.id]=fit_scan(s)
            return region_geometry(r,s,self._fits[s.id])
        return None

    def spatial(self,id,bounds):
        if bounds is None:
            return "not-filtered"
        if id is None:
            return "unknown"
        if id not in self._geometry:
            shapes=[];unknown=False
            if id in self.places:
                p=self.places[id]
                if p.coordinates is None:
                    unknown=True
                else:
                    shapes.append(Point(*p.coordinates))
            else:
                n=self.nodes[id]
                if n.coordinates is not None:
                    shapes.append(Point(*n.coordinates))
                g=self.raw_region(n)
                if g is not None:
                    shapes.extend(seam_parts(geometry(g)))
                for pid in n.place_ids:
                    p=self.places[pid]
                    if p.coordinates is None:
                        unknown=True
                    else:
                        shapes.append(Point(*p.coordinates))
            self._geometry[id]=(shapes,unknown or not shapes)
        shapes,unknown=self._geometry[id]
        bs=boxes(bounds)
        for g in shapes:
            if any(g.intersects(b) for b in bs):
                return "intersects"
            if g.geom_type=="Point" and abs(g.x)==180 and any(Point(-g.x,g.y).intersects(b) for b in bs):
                return "intersects"
        return "unknown" if unknown else "outside"

    def endpoint(self,id,q):
        if id is None:
            return None
        if id in self.places:
            p=self.places[id]
            return {"kind":"place","record":p.model_dump(mode="json"),
                    "source_ids":sorted(set(p.source_ids+[sid for a in p.aliases for sid in a.source_ids])),
                    "date_match":"not-applicable","spatial_match":self.spatial(id,q.bounds)}
        n=self.nodes[id]
        linked_sources={sid for pid in n.place_ids for sid in self.places[pid].source_ids}
        return {"kind":n.kind,"record":n.model_dump(mode="json"),"source_ids":sorted(set(n.source_ids)|linked_sources),
                "date_match":n.temporal.match(q.date) if q.date else "not-filtered","spatial_match":self.spatial(id,q.bounds)}

    def query(self,query):
        q=query if isinstance(query,Query) else Query.model_validate(query)
        if not set(q.view_ids)<=self.views.keys():
            fail("unknown comparison view")
        rows=[];budget=0
        for a in sorted(self.lab.assertions,key=lambda a:(a.view_id,a.id)):
            if q.view_ids and a.view_id not in q.view_ids:
                continue
            temporal=a.temporal.match(q.date) if q.date else "not-filtered"
            if not q.include_disjoint and temporal=="disjoint":
                continue
            subject=self.endpoint(a.subject,q)
            obj=self.endpoint(a.object_id,q)
            matches=[subject["spatial_match"]]+([obj["spatial_match"]] if obj else [])
            spatial="not-filtered" if q.bounds is None else "intersects" if "intersects" in matches else "unknown" if "unknown" in matches else "outside"
            if not q.include_disjoint and spatial=="outside":
                continue
            sources=sorted(set(a.source_ids+subject["source_ids"]+(obj["source_ids"] if obj else [])))
            rows.append({"assertion":a.model_dump(mode="json"),"subject":subject,"object":obj,
                         "date_match":temporal,"spatial_match":spatial,
                         "assertion_source_ids":a.source_ids,
                         "sources":[self.sources[s].model_dump(mode="json") for s in sources],
                         "missing_assertion_evidence":not a.source_ids})
            budget+=len(canonical(rows[-1]))
            if budget>24*1024*1024:
                fail("evidence query result exceeds 24 MiB; narrow dates, region or views")
        groups={}
        for row in rows:
            key=row["assertion"]["view_id"]
            groups.setdefault(key,[]).append(row)
        disputes={}
        for row in rows:
            key=row["assertion"]["dispute_group"]
            if key:
                disputes.setdefault(key,[]).append(row["assertion"]["id"])
        return {"query":q.model_dump(mode="json"),"date_description":describe(q.date) if q.date else None,
                "coverage_note":self.lab.coverage_note,
                "views":[{"view":self.views[v].model_dump(mode="json"),"claims":claims} for v,claims in groups.items()],
                "dispute_groups":disputes,
                "qualification":"Overlap classifications are date/region matches only, not truth labels. Unknown/possible remain visible.",
                "claim_count":len(rows)}

    def audit(self):
        issues=[]
        used=set()
        for p in self.lab.places:
            used.update(p.source_ids)
            if p.coordinates is None:
                issues.append({"id":p.id,"kind":"missing-place-coordinates"})
            for a in p.aliases:
                used.update(a.source_ids)
                if a.temporal.kind=="unknown":
                    issues.append({"id":p.id+"/"+a.id,"kind":"unknown-name-validity"})
        for n in self.lab.nodes:
            used.update(n.source_ids)
            if not n.source_ids:
                issues.append({"id":n.id,"kind":"missing-node-evidence"})
            if n.temporal.kind=="unknown":
                issues.append({"id":n.id,"kind":"unknown-node-date"})
            if n.kind=="region-version" and n.region_geometry is None and n.digitized_id is None:
                issues.append({"id":n.id,"kind":"missing-region-geometry"})
            if n.coordinates is None and not n.place_ids and n.region_geometry is None and n.digitized_id is None:
                issues.append({"id":n.id,"kind":"missing-node-location"})
        for a in self.lab.assertions:
            used.update(a.source_ids)
            if not a.source_ids:
                issues.append({"id":a.id,"kind":"missing-assertion-evidence"})
            if a.temporal.kind=="unknown":
                issues.append({"id":a.id,"kind":"unknown-assertion-date"})
        for s in self.lab.scans:
            used.add(s.source_id)
            for c in s.controls:
                used.update(c.source_ids)
            try:
                f=fit_scan(s)
                if not f["holdout"]["count"]:
                    issues.append({"id":s.id,"kind":"missing-independent-holdout"})
            except ValueError as exc:
                issues.append({"id":s.id,"kind":"unfitted-scan","detail":str(exc)})
        for r in self.lab.resolutions:
            p=self.places.get(r.place_id)
            if p is None or not any(a.id==r.alias_id for a in p.aliases):
                issues.append({"id":r.id,"kind":"historical-resolution-target-no-longer-present"})
        # Check cross-scan intersections in the seam-normalized QA plane.
        # Never interpret degree² overlap as a physical or historical area.
        from shapely.strtree import STRtree
        digitized=[]
        for r in sorted(self.lab.regions,key=lambda x:x.id):
            s=self.scans[r.scan_id]
            if s.id not in self._fits:
                self._fits[s.id]=fit_scan(s)
            shape=unary_union(list(seam_parts(geometry(region_geometry(r,s,self._fits[s.id])))))
            digitized.append((r,shape))
        tree=STRtree([shape for _,shape in digitized]);cross=[]
        for i,(r,shape) in enumerate(digitized):
            for j in sorted(map(int,tree.query(shape,predicate="intersects"))):
                other,g=digitized[j]
                if j<=i or r.scan_id==other.scan_id:
                    continue
                overlap=float(shape.intersection(g).area)
                if overlap>1e-12:
                    cross.append({"regions":[r.id,other.id],"scans":[r.scan_id,other.scan_id],"overlap_degree2_qa":round(overlap,12),"warning":"approximate cross-scan overlap; no physical area inference"})
                    if len(cross)>=10000:
                        fail("cross-scan overlap report exceeds budget")
        return {"lab_sha256":sha(canonical(self.lab)),"coverage_note":self.lab.coverage_note,
                "counts":{"sources":len(self.sources),"places":len(self.places),"nodes":len(self.nodes),"assertions":len(self.lab.assertions),
                          "scans":len(self.scans),"regions":len(self.regions),"confirmed_resolutions":len(self.lab.resolutions)},
                "issues":sorted(issues,key=lambda x:(x["kind"],x["id"])),
                "source_audit":[{"source":s.model_dump(mode="json"),"referenced":s.id in used} for s in sorted(self.lab.sources,key=lambda s:s.id)],
                "region_overlap_warnings":[*overlap_warnings(self.lab.regions),*cross],
                "qualification":"Authored assertions and source declarations, not automated fact or legal-rights verification."}
