"""Analytically integrated Gaussian cell masses on an equal-area grid."""
from __future__ import annotations
import math
from typing import Literal
import numpy as np
from pydantic import Field,model_validator
from .project import StrictModel,Slug,Number,fail
from .spatial_analysis import XMAX,YMAX

class DensityPoint(StrictModel):
    id:Slug
    xy:list[Number]
    weight:Number=Field(ge=0,le=1e15)
    source_ids:list[Slug]=Field(min_length=1,max_length=100)
    @model_validator(mode="after")
    def valid(self):
        if len(self.xy)!=2 or abs(self.xy[0])>XMAX or abs(self.xy[1])>YMAX: fail("density position outside EPSG:6933 bounds")
        return self

class DensityPlan(StrictModel):
    crs:Literal["EPSG:6933"]="EPSG:6933"
    bounds:list[Number]
    nx:int=Field(ge=1,le=256)
    ny:int=Field(ge=1,le=256)
    bandwidth_m:Number=Field(gt=0,le=1e7)
    edge_policy:Literal["truncate","renormalize"]="truncate"
    weight_unit:str=Field(min_length=1,max_length=80)
    points:list[DensityPoint]=Field(max_length=5000)
    @model_validator(mode="after")
    def valid(self):
        if len(self.bounds)!=4: fail("bounds need xmin,ymin,xmax,ymax")
        x0,y0,x1,y1=self.bounds
        if not (-XMAX<=x0<x1<=XMAX and -YMAX<=y0<y1<=YMAX): fail("invalid density bounds")
        if (x1-x0)/self.nx<.001 or (y1-y0)/self.ny<.001: fail("density cell below millimetre")
        if self.bandwidth_m<.001: fail("bandwidth below millimetre")
        if len(self.points)*self.nx*self.ny>20_000_000: fail("density work budget exceeded")
        if len({p.id for p in self.points})!=len(self.points): fail("duplicate density point")
        if any(not (x0<=p.xy[0]<=x1 and y0<=p.xy[1]<=y1) for p in self.points): fail("density inputs must lie inside explicit domain")
        return self

def probabilities(edges,mean,sigma):
    # Stable difference in tails using erfc; crossing mean uses erf.
    a=[(x-mean)/(sigma*math.sqrt(2.)) for x in edges]
    out=[]
    for lo,hi in zip(a,a[1:]):
        if lo>=0: p=(math.erfc(lo)-math.erfc(hi))/2
        elif hi<=0: p=(math.erfc(-hi)-math.erfc(-lo))/2
        else: p=(math.erf(hi)-math.erf(lo))/2
        out.append(max(0.,p))
    return np.asarray(out,dtype=np.float64)

def density(plan):
    x0,y0,x1,y1=plan.bounds
    xe=np.linspace(x0,x1,plan.nx+1);ye=np.linspace(y0,y1,plan.ny+1)
    mass=np.zeros((plan.ny,plan.nx),dtype=np.float64)
    expected=[]
    for point in sorted(plan.points,key=lambda p:p.id):
        if point.weight==0: continue
        px=probabilities(xe,point.xy[0],plan.bandwidth_m)
        py=probabilities(ye,point.xy[1],plan.bandwidth_m)
        retained=float(px.sum()*py.sum())
        if retained<=0: fail("Gaussian retained mass underflow")
        factor=point.weight/retained if plan.edge_policy=="renormalize" else point.weight
        mass+=np.outer(py,px)*factor
        expected.append(point.weight if plan.edge_policy=="renormalize" else point.weight*retained)
    input_mass=math.fsum(p.weight for p in plan.points)
    total=math.fsum(map(float,mass.flat))
    target=math.fsum(expected)
    if not math.isclose(total,target,rel_tol=1e-12,abs_tol=1e-12): fail("density mass accounting failed")
    area=(x1-x0)*(y1-y0)/(plan.nx*plan.ny)
    values=mass/(area/1e6)
    if not np.isfinite(values).all(): fail("density overflow")
    return {"crs":plan.crs,"bounds":plan.bounds,"nx":plan.nx,"ny":plan.ny,"bandwidth_m":plan.bandwidth_m,
            "edge_policy":plan.edge_policy,"weight_unit":plan.weight_unit,"unit":plan.weight_unit+" / km²",
            "cell_area_m2":area,"input_mass":input_mass,"retained_mass":total,
            "outside_mass":0. if plan.edge_policy=="renormalize" else max(0.,input_mass-total),
            "expected_retained_mass":target,"absolute_mass_error":abs(total-target),
            "mass":mass.tolist(),"values":values.tolist(),"maximum":float(values.max()),
            "source_ids":sorted({s for p in plan.points for s in p.source_ids}),
            "qualification":"Gaussian smoothing in projected equal-area plane, not inferred population. Rows south to north. Renormalization conditions each kernel on the domain; not boundary-unbiased estimation."}
