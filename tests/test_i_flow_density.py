import math
import pytest
import numpy as np
from aetheratlas.flow_analysis import FlowPlan,analyze
from aetheratlas.density_analysis import DensityPlan,density

def n(id): return {"id":id,"label":id,"source_ids":["s"]}
def e(id,a,b,w,t=1):return {"id":id,"origin":a,"destination":b,"weight":w,"time":t,"source_ids":["s"]}
def test_flow_multiplicity_and_conservation():
    plan=FlowPlan(purpose="civilian-trade",unit="kg",layout="circular",conservation="balanced-nodes",nodes=[n("a"),n("b")],edges=[e("p","a","b",2),e("q","a","b",3),e("r","b","a",5),e("self","a","a",4),e("z","b","b",0),e("p","a","b",10,2),e("r","b","a",None,2)])
    a=analyze(plan,1);b=analyze(plan,2)
    assert a["fixed_max"]==b["fixed_max"]==10
    assert len(a["edges"])==5 and a["matrix"][1]["total"]==5
    assert {v["balance"] for v in a["balances"]}=={"pass"}
    assert {v["balance"] for v in b["balances"]}=={"unknown"}
    assert next(v for v in a["edges"] if v["id"]=="z")["width_fraction"]==0
    assert next(v for v in b["edges"] if v["id"]=="r")["width_fraction"] is None
    assert next(v for v in a["edges"] if v["id"]=="p")["lane"]==next(v for v in b["edges"] if v["id"]=="p")["lane"]
def test_density_analytic_and_convergence():
    def plan(n,edge="truncate",points=None):
        return DensityPlan(bounds=[-1000.,-1000.,1000.,1000.],nx=n,ny=n,bandwidth_m=500.,edge_policy=edge,weight_unit="kg",points=[{"id":"a","xy":[0.,0.],"weight":10.,"source_ids":["s"]}] if points is None else points)
    a=density(plan(4));b=density(plan(8))
    exact=10*math.erf(math.sqrt(2))**2
    assert a["retained_mass"]==pytest.approx(exact,rel=1e-13)
    assert b["retained_mass"]==pytest.approx(exact,rel=1e-13)
    arr=np.array(a["mass"]);assert np.allclose(arr,arr[::-1,:]) and np.allclose(arr,arr[:,::-1])
    refined=np.array(b["mass"]).reshape(4,2,4,2).sum(axis=(1,3))
    assert np.allclose(arr,refined,rtol=1e-12,atol=1e-12)
    assert density(plan(4,"renormalize"))["retained_mass"]==pytest.approx(10)
    assert density(plan(4,points=[]))["maximum"]==0
    edge=[{"id":"a","xy":[1000.,1000.],"weight":1.,"source_ids":["s"]}]
    assert density(plan(4,points=edge))["retained_mass"]<.25
    assert density(plan(4,"renormalize",edge))["retained_mass"]==pytest.approx(1)
