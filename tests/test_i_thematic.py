import pytest
from aetheratlas.thematic_analysis import ThemePlan,transform
def o(id,t,n,d=None): return {"region":id,"time":t,"numerator":n,"denominator":d,"source_ids":["s"]}
def test_rate_and_fixed_domain():
    p=ThemePlan(unit="per 1000",numerator_unit="cases",denominator_unit="people",mode="rate",scale=1000.,classification="manual",bins=[0.,10.,100.],observations=[o("a",1,0,100),o("a",2,1,100),o("b",1,5,0),o("b",2,None,100),o("c",1,1,None)])
    r=transform(p);by={(v["region"],v["time"]):v for v in r["rows"]}
    assert by["a",1]["value"]==0 and by["a",2]["value"]==10
    assert by["a",2]["class"]==1
    assert by["b",1]["missing_reason"]=="zero denominator"
    assert by["b",2]["value"] is None and by["c",1]["missing_reason"]=="missing denominator"
    assert r["bins"]==[0,10,100]
def test_quantile_ties_and_constant():
    p=ThemePlan(unit="kg",numerator_unit="kg",classification="quantile",observations=[o(str(i),1,v) for i,v in enumerate([0,0,0,1,10,100])])
    r=transform(p);assert r["bins"]==[0,1,10,100];assert {v["class"] for v in r["rows"] if v["value"]==0}=={0}
    p=ThemePlan(unit="kg",numerator_unit="kg",observations=[o("a",1,2),o("b",2,2)])
    assert transform(p)["bins"]==[2,2]
    assert transform(ThemePlan(unit="kg",numerator_unit="kg",observations=[]))["bins"]==[]
