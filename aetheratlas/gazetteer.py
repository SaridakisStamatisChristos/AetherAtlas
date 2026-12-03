"""Local, source-aware, non-merging gazetteer."""
from __future__ import annotations
import unicodedata
from pydantic import Field,model_validator
from shapely.geometry import Point,box
from shapely.strtree import STRtree
from .project import StrictModel,Slug,Number,position,fail,canonical,sha
from .chronology import Temporal,DateRange

class Alias(StrictModel):
    id:Slug
    name:str=Field(min_length=1,max_length=200)
    language:str=Field(default="und",pattern=r"^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$",max_length=40)
    temporal:Temporal=Field(default_factory=Temporal)
    source_ids:list[Slug]=Field(min_length=1,max_length=100)

class Place(StrictModel):
    id:Slug
    label:str=Field(min_length=1,max_length=200)
    coordinates:list[Number]|None=None
    location_note:str=Field(default="",max_length=1000)
    source_ids:list[Slug]=Field(min_length=1,max_length=100)
    aliases:list[Alias]=Field(min_length=1,max_length=100)

    @model_validator(mode="after")
    def valid(self):
        if self.coordinates is not None:
            position(self.coordinates)
        if len({a.id for a in self.aliases})!=len(self.aliases):
            fail("duplicate alias ID within place")
        return self

class Search(StrictModel):
    name:str=Field(min_length=1,max_length=200)
    language:str|None=Field(default=None,pattern=r"^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$",max_length=40)
    date:DateRange|None=None
    bounds:list[Number]|None=None

    @model_validator(mode="after")
    def valid(self):
        if self.bounds is not None:
            validate_bounds(self.bounds)
        if not fold(self.name):
            fail("search name cannot be blank")
        return self

class Resolution(StrictModel):
    id:Slug
    query:Search
    candidates:list[str]=Field(min_length=1,max_length=20000)
    place_id:Slug
    alias_id:Slug
    candidate_sha256:str=Field(pattern=r"^[0-9a-f]{64}$")
    candidate_snapshot:list[dict]=Field(min_length=1,max_length=20000)
    rationale:str=Field(min_length=1,max_length=1000)

    @model_validator(mode="after")
    def audit_integrity(self):
        if len(canonical(self.candidate_snapshot))>1024*1024:
            fail("confirmation snapshot exceeds 1 MiB; narrow alias query")
        if any(not isinstance(row.get("place_id"),str) or not isinstance(row.get("alias_id"),str) for row in self.candidate_snapshot):
            fail("invalid candidate snapshot identity")
        ids=[row["place_id"]+"/"+row["alias_id"] for row in self.candidate_snapshot]
        if ids!=self.candidates or sha(canonical(self.candidate_snapshot))!=self.candidate_sha256 or self.place_id+"/"+self.alias_id not in ids:
            fail("confirmation candidate snapshot hash or selected identity mismatch")
        return self

def fold(value):
    # Unicode casefold first (including Greek final sigma), then remove marks.
    return " ".join("".join(c for c in unicodedata.normalize("NFKD",value.casefold())
                            if not unicodedata.category(c).startswith("M")).split())

def exact(value):
    return " ".join(unicodedata.normalize("NFC",value).casefold().split())

def validate_bounds(bounds):
    if len(bounds)!=4:
        fail("bounds must be west,south,east,north")
    w,s,e,n=bounds
    if not (-180<=w<=180 and -180<=e<=180 and w!=e and -90<=s<n<=90):
        fail("invalid CRS84 bounds; west>east denotes dateline crossing")
    return bounds

def boxes(bounds):
    w,s,e,n=validate_bounds(bounds)
    return [box(w,s,e,n)] if w<e else [box(w,s,180,n),box(-180,s,e,n)]

class Gazetteer:
    def __init__(self,places):
        self.places={p.id:p for p in places}
        self.located=tuple(p for p in places if p.coordinates is not None)
        self.index=STRtree([Point(*p.coordinates) for p in self.located])

    def spatial(self,bounds):
        found=set()
        for b in boxes(bounds):
            for i in self.index.query(b,predicate="covers"):
                found.add(self.located[int(i)].id)
        # +180 and -180 are the same meridian, including exact boundary hits.
        w,_,e,_=bounds
        if w== -180 or e==180 or w>e:
            for p in self.located:
                if abs(p.coordinates[0])==180 and bounds[1]<=p.coordinates[1]<=bounds[3]:
                    found.add(p.id)
        return found

    def search(self,query):
        q=query if isinstance(query,Search) else Search.model_validate(query)
        selected=self.spatial(q.bounds) if q.bounds is not None else None
        wanted=fold(q.name)
        rows=[];budget=0
        for p in self.places.values():
            if selected is not None and p.coordinates is not None and p.id not in selected:
                continue
            for a in p.aliases:
                if q.language is not None and q.language.casefold()!=a.language.casefold():
                    continue
                actual=fold(a.name)
                if wanted not in actual:
                    continue
                rank=0 if exact(q.name)==exact(a.name) else 1 if actual==wanted else 2
                match=a.temporal.match(q.date) if q.date else "not-filtered"
                if match=="disjoint":
                    continue
                rows.append({"place_id":p.id,"alias_id":a.id,"name":a.name,"language":a.language,
                             "label":p.label,"coordinates":p.coordinates,"location_note":p.location_note,
                             "date_match":match,"spatial_match":"unknown" if p.coordinates is None else "inside" if selected is not None else "not-filtered",
                             "source_ids":sorted(set(p.source_ids+a.source_ids)),"rank":rank})
                budget+=len(canonical(rows[-1]))
                if budget>16*1024*1024 or len(rows)>5000:
                    fail("too many gazetteer candidates; narrow the name/date/region query")
        order={"definite":0,"possible":1,"unknown":2,"not-filtered":0}
        rows.sort(key=lambda x:(x["rank"],order[x["date_match"]],x["place_id"],x["alias_id"]))
        return {"query":q.model_dump(mode="json"),"candidates":rows,
                "candidate_sha256":sha(canonical(rows)),
                "resolution":"unresolved","ambiguous":len({x["place_id"] for x in rows})>1}

    def confirm(self,query,place_id,alias_id,candidate_sha256,rationale,id):
        result=self.search(query)
        if result["candidate_sha256"]!=candidate_sha256:
            fail("gazetteer candidates changed; search again before confirming")
        if not any(x["place_id"]==place_id and x["alias_id"]==alias_id for x in result["candidates"]):
            fail("selected place/alias is not a current candidate")
        return Resolution(id=id,query=result["query"],candidates=[x["place_id"]+"/"+x["alias_id"] for x in result["candidates"]],
                          place_id=place_id,alias_id=alias_id,candidate_sha256=candidate_sha256,candidate_snapshot=result["candidates"],rationale=rationale)
