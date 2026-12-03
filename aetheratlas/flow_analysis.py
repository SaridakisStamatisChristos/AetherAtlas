"""Civilian directed OD observations; not geographic routes or navigation."""
from __future__ import annotations
from typing import Literal
import math
from pydantic import Field,model_validator
from .project import StrictModel,Slug,Number,fail
from .spatial_analysis import XMAX,YMAX

class FlowNode(StrictModel):
    id:Slug
    label:str=Field(min_length=1,max_length=160)
    xy:list[Number]|None=None
    source_ids:list[Slug]=Field(min_length=1,max_length=100)
    @model_validator(mode="after")
    def valid(self):
        if self.xy is not None and (len(self.xy)!=2 or abs(self.xy[0])>XMAX or abs(self.xy[1])>YMAX):
            fail("flow node position outside declared EPSG:6933 domain")
        return self

class FlowEdge(StrictModel):
    id:Slug
    origin:Slug
    destination:Slug
    time:int=Field(ge=-100000,le=100000)
    weight:Number|None=Field(ge=0,le=1e15)
    source_ids:list[Slug]=Field(min_length=1,max_length=100)

class FlowPlan(StrictModel):
    purpose:Literal["civilian-trade","civilian-migration","abstract-network"]
    unit:str=Field(min_length=1,max_length=80)
    layout:Literal["geographic","circular"]="geographic"
    conservation:Literal["not-declared","balanced-nodes"]="not-declared"
    balance_tolerance:Number=Field(default=0.,ge=0,le=1e12)
    nodes:list[FlowNode]=Field(min_length=1,max_length=1000)
    edges:list[FlowEdge]=Field(max_length=10000)
    @model_validator(mode="after")
    def valid(self):
        ids={n.id for n in self.nodes}
        if len(ids)!=len(self.nodes): fail("duplicate flow node ID")
        if len({(e.id,e.time) for e in self.edges})!=len(self.edges): fail("duplicate edge/time")
        known={}
        for e in self.edges:
            if e.origin not in ids or e.destination not in ids: fail("unknown flow endpoint")
            pair=(e.origin,e.destination)
            if e.id in known and known[e.id]!=pair: fail("stable edge ID changed endpoints")
            known[e.id]=pair
        if self.layout=="geographic":
            if any(n.xy is None for n in self.nodes): fail("geographic layout requires every node position")
        if self.conservation=="not-declared" and self.balance_tolerance!=0: fail("balance tolerance requires declared conservation")
        return self

def analyze(plan,time=None):
    nodes=sorted(plan.nodes,key=lambda n:n.id)
    times=sorted({e.time for e in plan.edges})
    if time is not None and time not in times: fail("unknown flow time")
    rows=sorted((e for e in plan.edges if time is None or e.time==time),key=lambda e:(e.time,e.origin,e.destination,e.id))
    maximum=max((e.weight for e in plan.edges if e.weight is not None),default=0.)
    # Stable lanes are allocated by unordered endpoint pair over all times.
    groups={}
    for e in plan.edges:
        groups.setdefault(tuple(sorted((e.origin,e.destination))),set()).add(e.id)
    lanes={eid:i-(len(ids)-1)/2 for ids in groups.values() for i,eid in enumerate(sorted(ids))}
    edges=[dict(e.model_dump(mode="json"),lane=lanes[e.id],width_fraction=None if e.weight is None else e.weight/maximum if maximum else 0.) for e in rows]
    matrices=[];balances=[]
    for t in (times if time is None else [time]):
        pairs={};incoming={n.id:[] for n in nodes};outgoing={n.id:[] for n in nodes}
        for e in rows:
            if e.time!=t: continue
            pairs.setdefault((e.origin,e.destination),[]).append(e)
            incoming[e.destination].append(e.weight);outgoing[e.origin].append(e.weight)
        for (a,b),es in sorted(pairs.items()):
            missing=sum(e.weight is None for e in es)
            matrices.append({"time":t,"origin":a,"destination":b,"edge_ids":[e.id for e in es],
                "known_sum":math.fsum(e.weight for e in es if e.weight is not None),"missing_count":missing,
                "total":None if missing else math.fsum(e.weight for e in es)})
        for n in nodes:
            a,b=incoming[n.id],outgoing[n.id]
            net=None if None in a or None in b else math.fsum(a)-math.fsum(b)
            state="not-declared" if plan.conservation=="not-declared" else "unknown" if net is None else "pass" if abs(net)<=plan.balance_tolerance else "fail"
            balances.append({"time":t,"node":n.id,"inflow":None if None in a else math.fsum(a),
                "outflow":None if None in b else math.fsum(b),"net":net,"balance":state})
    positions={n.id:n.xy for n in nodes} if plan.layout=="geographic" else {n.id:[math.cos(2*math.pi*i/len(nodes)),math.sin(2*math.pi*i/len(nodes))] for i,n in enumerate(nodes)}
    return {"unit":plan.unit,"purpose":plan.purpose,"layout":plan.layout,"times":times,"time":time,"nodes":[n.model_dump(mode="json") for n in nodes],
            "positions":positions,"edges":edges,"matrix":matrices,"balances":balances,"fixed_max":maximum,
            "conservation":plan.conservation,"balance_tolerance":plan.balance_tolerance,
            "qualification":"Only supplied directed connections; geographic links are schematic, not observed paths. Missing weights are not zero. Matrix absent cells are not observed."}
