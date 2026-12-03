"""Fixed-domain thematic transforms with explicit denominators and missingness."""
from __future__ import annotations
import math
from typing import Literal
from pydantic import Field,model_validator
from .project import StrictModel,Slug,Number,fail

PALETTES={"blue":["#eff3ff","#bdd7e7","#6baed6","#3182bd","#08519c"],
          "viridis":["#440154","#3b528b","#21918c","#5ec962","#fde725"]}

class Observation(StrictModel):
    region:Slug
    time:int=Field(ge=-100000,le=100000)
    numerator:Number|None
    denominator:Number|None=None
    uncertainty:list[Number]|None=None
    source_ids:list[Slug]=Field(min_length=1,max_length=100)
    @model_validator(mode="after")
    def valid(self):
        if self.uncertainty is not None and (len(self.uncertainty)!=2 or self.uncertainty[0]>self.uncertainty[1]): fail("uncertainty must be ordered bounds in output units")
        return self

class ThemePlan(StrictModel):
    unit:str=Field(min_length=1,max_length=80)
    numerator_unit:str=Field(min_length=1,max_length=80)
    denominator_unit:str|None=None
    mode:Literal["raw","rate"]="raw"
    scale:Number=Field(default=1.,gt=0,le=1e12)
    classification:Literal["equal","quantile","manual"]="equal"
    classes:int=Field(default=5,ge=2,le=5)
    bins:list[Number]=Field(default_factory=list,max_length=6)
    palette:Literal["blue","viridis"]="blue"
    observations:list[Observation]=Field(max_length=50000)
    @model_validator(mode="after")
    def valid(self):
        if len({(o.region,o.time) for o in self.observations})!=len(self.observations): fail("duplicate region/time observation")
        if self.mode=="rate" and not self.denominator_unit: fail("rate denominator unit required")
        if self.mode=="raw" and (self.denominator_unit is not None or self.scale!=1 or any(o.denominator is not None for o in self.observations)): fail("raw mode cannot silently ignore denominator or scale")
        if any(o.denominator is not None and o.denominator<0 for o in self.observations): fail("negative denominator")
        if self.classification=="manual":
            if len(self.bins)<2 or any(a>=b for a,b in zip(self.bins,self.bins[1:])): fail("manual bins must strictly increase")
        elif self.bins: fail("automatic classification cannot include manual bins")
        return self

def transform(plan):
    rows=[]
    for o in sorted(plan.observations,key=lambda x:(x.time,x.region)):
        v=o.numerator;reason=None
        if v is None: reason="missing numerator"
        elif plan.mode=="rate":
            if o.denominator is None: v=None;reason="missing denominator"
            elif o.denominator==0: v=None;reason="zero denominator"
            else: v=v/o.denominator*plan.scale
        if v is not None and not math.isfinite(v): fail("rate overflow")
        if o.uncertainty is not None and (v is None or not o.uncertainty[0]<=v<=o.uncertainty[1]): fail("uncertainty bounds must enclose a defined transformed value")
        rows.append({"region":o.region,"time":o.time,"numerator":o.numerator,"denominator":o.denominator,"value":v,"missing_reason":reason,"uncertainty":o.uncertainty,"source_ids":o.source_ids})
    vals=sorted(r["value"] for r in rows if r["value"] is not None)
    if plan.classification=="manual":
        bins=plan.bins
        if vals and (vals[0]<bins[0] or vals[-1]>bins[-1]): fail("value outside manual classification range")
    elif not vals: bins=[]
    elif vals[0]==vals[-1]: bins=[vals[0],vals[-1]]
    elif plan.classification=="quantile":
        # Nearest rank cuts, half-open intervals except last. Tied values
        # never split; duplicate cut points collapse, unequal class counts allowed.
        bins=sorted(set([vals[0],vals[-1]]+[vals[math.ceil(i*len(vals)/plan.classes)-1] for i in range(1,plan.classes)]))
    else:
        lo,hi=vals[0],vals[-1]
        bins=sorted(set([lo,hi]+[lo*(1-i/plan.classes)+hi*(i/plan.classes) for i in range(1,plan.classes)]))
    import bisect
    count=max(0,len(bins)-1)
    colors=PALETTES[plan.palette]
    palette=[colors[round(i*4/max(1,count-1))] for i in range(count)]
    for row in rows:
        v=row["value"]
        row["class"]=None if v is None else min(count-1,max(0,bisect.bisect_right(bins,v)-1))
    return {"unit":plan.unit,"numerator_unit":plan.numerator_unit,"denominator_unit":plan.denominator_unit,"scale":plan.scale,"mode":plan.mode,"classification":plan.classification,"bins":bins,"colors":palette,"missing_color":"#c4c6c8","rows":rows,"qualification":"Fixed all-time breaks; [lower, upper) except final closed; ties never split; uncertainty is user-supplied output-unit bounds."}
