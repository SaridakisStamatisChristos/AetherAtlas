import pytest
from aetheratlas.spatial_analysis import VectorSet,measure,spatial_join
from aetheratlas.project import AtlasError

def f(id,g): return {"id":id,"geometry":g,"source_ids":["s"]}
def poly(a,b,c,d):return {"type":"Polygon","coordinates":[[[a,b],[c,b],[c,d],[a,d],[a,b]]]}
def vs(fs,crs="EPSG:6933"):return VectorSet(crs=crs,features=fs)
def test_holes_boundary_and_multiplicity():
    g=poly(0,0,10,10);g["coordinates"].append([[3,3],[7,3],[7,7],[3,7],[3,3]])
    left=vs([f("a",g),f("b",poly(0,0,2,2))])
    right=vs([f("inside",{"type":"Point","coordinates":[1,1]}),f("boundary",{"type":"Point","coordinates":[0,1]}),f("hole",{"type":"Point","coordinates":[5,5]})])
    assert measure(left)["rows"][0]["area_m2"]==84
    assert measure(left)["rows"][0]["length_m"]==56
    assert len(spatial_join(left,right,"contains")["pairs"])==2
    assert len(spatial_join(left,right,"covers")["pairs"])==4
    assert len(spatial_join(left,right,"touches")["pairs"])==2
    overlay=spatial_join(left,vs([f("c",poly(1,1,4,4))]),"intersection")
    assert [r["area_m2"] for r in overlay["pairs"]]==[8,1]
    near=spatial_join(vs([f("p",{"type":"Point","coordinates":[0,0]})]),vs([f("x",{"type":"Point","coordinates":[1,0]}),f("y",{"type":"Point","coordinates":[-1,0]})]),"nearest")
    assert len(near["pairs"])==2 and all(r["distance_m"]==1 for r in near["pairs"])
    with pytest.raises(AtlasError,match="CRS mismatch"):spatial_join(left,vs([],"OGC:CRS84"))
def test_wgs84_reference():
    s=vs([f("line",{"type":"LineString","coordinates":[[0,0],[1,0]]}),f("square",poly(0,0,1,1))],"OGC:CRS84")
    r=measure(s)["rows"]
    assert r[0]["length_m"]==pytest.approx(111319.490793,abs=.01)
    assert r[1]["area_m2"]==pytest.approx(12308778361.47,rel=1e-8)
    with pytest.raises(AtlasError,match="planar"):spatial_join(s,s)


def test_projected_metres_not_geographic_degrees():
    large=poly(100000.,200000.,200000.,300000.)
    assert measure(vs([f("area",large)]))["rows"][0]["area_m2"]==1e10
    with pytest.raises(ValueError,match="CRS84"):
        vs([f("area",large)],"OGC:CRS84")
    for bad in ([18000000.,0.],[0.,8000000.],[True,1.],[0.,0.,1.]):
        with pytest.raises(ValueError):
            vs([f("bad",{"type":"Point","coordinates":bad})])
