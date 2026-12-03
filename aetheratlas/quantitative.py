"""One bounded analysis document and query for table/map/chart/export."""
from __future__ import annotations
from pathlib import Path
import threading
from pydantic import Field,model_validator
from typing import Literal
from .project import StrictModel,Slug,Source,Number,MAX_JSON,canonical,sha,read_json,atomic_write,local_path,fail
from .workspace import RevisionConflict
from .spatial_analysis import VectorSet,measure,spatial_join,XMAX,YMAX
from .thematic_analysis import ThemePlan,transform
from .flow_analysis import FlowPlan,analyze
from .density_analysis import DensityPlan,density

class Quantitative(StrictModel):
    schema_version:Literal[1]=1
    title:str=Field(min_length=1,max_length=200)
    qualification:str=Field(min_length=1,max_length=2000)
    sources:list[Source]=Field(min_length=1,max_length=1000)
    extent:list[Number]
    regions:VectorSet
    thematic:ThemePlan
    vector_left:VectorSet|None=None
    vector_right:VectorSet|None=None
    predicate:Literal["intersects","contains","covers","within","touches","nearest","intersection"]="intersects"
    flow:FlowPlan|None=None
    density_grid:DensityPlan|None=None
    @model_validator(mode="after")
    def valid(self):
        if len(self.extent)!=4: fail("map extent must be projected xmin,ymin,xmax,ymax")
        x0,y0,x1,y1=self.extent
        if not (-XMAX<=x0<x1<=XMAX and -YMAX<=y0<y1<=YMAX): fail("invalid EPSG:6933 extent")
        if self.regions.crs!="EPSG:6933": fail("thematic regions require explicit EPSG:6933")
        if len(self.regions.features)>1000: fail("thematic region cap")
        ids={s.id for s in self.sources}
        if len(ids)!=len(self.sources): fail("duplicate source ID")
        def refs(xs):
            if not set(xs)<=ids or len(set(xs))!=len(xs): fail("unknown/duplicate quantitative source ID")
        region_ids={f.id for f in self.regions.features}
        for f in self.regions.features:
            if self.regions.shape(f).geom_type not in ("Polygon","MultiPolygon"): fail("thematic regions must be polygonal")
            a,b,c,d=self.regions.shape(f).bounds
            if a<x0 or b<y0 or c>x1 or d>y1: fail("thematic region outside fixed extent")
        for ds in (self.regions,self.vector_left,self.vector_right):
            if ds:
                for f in ds.features: refs(f.source_ids)
        if self.vector_right is not None and self.vector_left is None: fail("vector right set requires left set")
        for o in self.thematic.observations:
            if o.region not in region_ids: fail("observation references unknown region")
            refs(o.source_ids)
        transform(self.thematic)
        if self.flow:
            for n in self.flow.nodes: refs(n.source_ids)
            for e in self.flow.edges: refs(e.source_ids)
            if len({e.time for e in self.flow.edges})>500: fail("flow time-slice cap")
        if self.density_grid:
            for p in self.density_grid.points: refs(p.source_ids)
        if len({o.time for o in self.thematic.observations})>500: fail("thematic time-slice cap")
        return self

class Query(StrictModel):
    time:int|None=None
    compare_time:int|None=None
    regions:list[Slug]=Field(default_factory=list,max_length=1000)
    selected:Slug|None=None
    @model_validator(mode="after")
    def valid(self):
        if len(set(self.regions))!=len(self.regions): fail("duplicate selected region")
        return self

def report(doc,query=None):
    q=query if isinstance(query,Query) else Query.model_validate(query or {})
    t=transform(doc.thematic)
    ids=sorted(f.id for f in doc.regions.features)
    chosen=sorted(q.regions or ids)
    if not set(chosen)<=set(ids): fail("unknown region filter")
    if q.selected is not None and q.selected not in chosen: fail("selected region must be visible")
    times=sorted({r["time"] for r in t["rows"]}|({e.time for e in doc.flow.edges} if doc.flow else set()))
    if not times: times=[0]
    time=times[0] if q.time is None else q.time
    if time not in times or (q.compare_time is not None and q.compare_time not in times): fail("unknown time slice")
    lookup={(r["region"],r["time"]):r for r in t["rows"]}
    def row(id,when):
        return lookup.get((id,when),{"region":id,"time":when,"numerator":None,"denominator":None,"value":None,
                   "missing_reason":"no observation","uncertainty":None,"source_ids":[],"class":None})
    selected=q.selected or (chosen[0] if chosen else None)
    if len(chosen)*len(times)>100000: fail("linked table/time budget; narrow region filter")
    rows=[row(id,time) for id in chosen]
    other=[row(id,q.compare_time) for id in chosen] if q.compare_time is not None else []
    series=[row(selected,when) for when in times] if selected else []
    # Numeric scale includes all values across all times, zero and declared uncertainty.
    values=[v for r in t["rows"] for v in ([r["value"]]+(r["uncertainty"] or [])) if v is not None]
    scale=[min([0.,*values]),max([0.,*values])]
    if scale[0]==scale[1]: scale=[0.,1.]
    if not (scale[1]-scale[0]<float("inf")): fail("unrepresentable chart scale")
    thematic={k:v for k,v in t.items() if k!="rows"}
    result={"title":doc.title,"qualification":doc.qualification,"input_sha256":sha(canonical(doc)),
            "query":{"time":time,"compare_time":q.compare_time,"regions":chosen,"selected":selected},
            "times":times,"axis_range":scale,"thematic":thematic,"rows":rows,"comparison":other,"series":series,
            "sources":[s.model_dump(mode="json") for s in sorted(doc.sources,key=lambda s:s.id)],
            "vector_measures":measure(doc.vector_left or doc.regions)}
    if doc.vector_right:
        result["vector_join"]=spatial_join(doc.vector_left,doc.vector_right,doc.predicate)
    if doc.flow:
        ft={e.time for e in doc.flow.edges}
        if time in ft: result["flow"]=analyze(doc.flow,time)
        else:
            result["flow"]=analyze(doc.flow)
            result["flow"].update(time=time,edges=[],matrix=[],balances=[])
    if doc.density_grid: result["density"]=density(doc.density_grid)
    if len(canonical(result))>32*1024*1024: fail("analysis result exceeds 32 MiB; reduce inputs")
    return result

class AnalysisStore:
    def __init__(self,root):
        self.root=Path(root).resolve()
        if not self.root.is_dir(): fail("existing workspace required")
        self.path=local_path(self.root,"analysis-lab.json",exists=False)
        self.lock=threading.RLock()
    def exists(self): return self.path.is_file()
    def snapshot(self):
        with self.lock:
            data=self.path.read_bytes() if self.path.stat().st_size<=MAX_JSON else fail("analysis document exceeds budget")
            if len(data)>MAX_JSON: fail("analysis document exceeds budget")
            doc=Quantitative.model_validate(read_json(self.path))
            if self.path.read_bytes()!=data: raise RevisionConflict("analysis changed during read")
            return doc,sha(data)
    def save(self,value,revision=None):
        with self.lock:
            doc=Quantitative.model_validate(value.model_dump(mode="json") if isinstance(value,Quantitative) else value)
            data=canonical(doc)
            if len(data)>MAX_JSON: fail("analysis document exceeds budget")
            if revision is None:
                if self.exists(): raise RevisionConflict("analysis already exists")
                atomic_write(self.path,data,overwrite=False)
            else:
                _,actual=self.snapshot()
                if actual!=revision: raise RevisionConflict("stale analysis revision")
                previous=self.path.read_bytes()
                if sha(previous)!=revision: raise RevisionConflict("analysis changed before save")
                atomic_write(local_path(self.root,"analysis-lab.last-good.json",exists=False),previous)
                atomic_write(self.path,data)
            return doc,sha(data)
