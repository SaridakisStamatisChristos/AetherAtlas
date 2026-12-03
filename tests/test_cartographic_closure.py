import json
import pytest
from shapely.geometry import box
from aetheratlas.geo import load_features, projected_coords, transformers, ellipsoidal_area
from aetheratlas.project import AtlasError
from aetheratlas.scene import Atlas
from aetheratlas.demo import create_example
from aetheratlas.render import font_supported

def polygon(w,s,e,n):
    return {"type":"Polygon","coordinates":[[[w,s],[e,s],[e,n],[w,n],[w,s]]]}

def test_reversed_edges_are_bit_exact():
    for kind in ("mercator","equal-earth","equirectangular"):
        proj=transformers(kind)[0].transform
        edge=[(13.125,24.5),(19.75,61.25)]
        assert projected_coords(edge,proj,7)==list(reversed(projected_coords(edge[::-1],proj,7)))

def test_declared_partition(tmp_path):
    p=tmp_path/"coverage.geojson"
    doc={"type":"FeatureCollection","atlas_topology":{"type":"partition","footprint":polygon(0,0,2,2)},
         "features":[{"type":"Feature","id":"a","geometry":polygon(0,0,1,2)},
                     {"type":"Feature","id":"b","geometry":polygon(1,0,2,2)}]}
    p.write_text(json.dumps(doc))
    fs,_=load_features(p)
    assert all(f.partition for f in fs.values())
    doc["features"][1]["geometry"]=polygon(1.1,0,2,2)
    p.write_text(json.dumps(doc))
    with pytest.raises(AtlasError,match="gaps"):
        load_features(p)
    doc["features"][1]["geometry"]=polygon(.9,0,2,2)
    p.write_text(json.dumps(doc))
    with pytest.raises(AtlasError,match="shared edges"):
        load_features(p)

def test_ellipsoidal_area_and_hole():
    # 1-degree WGS84 equatorial geodesic quadrilateral, reference GeographicLib.
    area=ellipsoidal_area(polygon(0,0,1,1))
    assert area==pytest.approx(12308778361.469452,rel=1e-10)
    outer=polygon(0,0,2,2)
    inner=polygon(.5,.5,1.5,1.5)
    combined={"type":"Polygon","coordinates":outer["coordinates"]+inner["coordinates"]}
    assert ellipsoidal_area(combined)==pytest.approx(ellipsoidal_area(outer)-ellipsoidal_area(inner),rel=1e-10)
    with pytest.raises(AtlasError):
        ellipsoidal_area(polygon(0,89,1,90))

def test_duplicate_city_labels_and_scale(tmp_path):
    atlas=Atlas(create_example(tmp_path/"trade","trade-network",seconds=1))
    frame=atlas.compile(0,"draft")
    svg=frame.display.svg()
    assert font_supported("Approx. 100 km")
    assert b"\xe2\x89\x88" not in svg
    for city in ("Athens","Rome","Tunis","Istanbul","Cairo"):
        assert svg.count(('aria-label="'+city+'"').encode())<=1


def test_altitude_is_explicitly_ignored(tmp_path):
    p=tmp_path/"alt.geojson"
    p.write_text(json.dumps({"type":"FeatureCollection","features":[
        {"type":"Feature","id":"p","geometry":{"type":"Point","coordinates":[10,20,123]}}]}))
    diagnostics=[]
    fs,n=load_features(p,repairs=diagnostics)
    assert (fs["p"].geometry.x,fs["p"].geometry.y)==(10,20)
    assert n==1 and diagnostics[0]["ignored_altitude_positions"]==1
    assert "altitude ignored" in diagnostics[0]["warning"]


def test_equal_earth_envelope_includes_exact_equator():
    from aetheratlas.geo import projected_envelope,project_xy
    extent=(-40,-.13,40,.44)
    lo,hi,_,_=projected_envelope("equal-earth",0,extent)
    assert lo==pytest.approx(project_xy(-40,0,"equal-earth")[0])
    assert hi==pytest.approx(project_xy(40,0,"equal-earth")[0])


def test_wrapped_multipart_and_mercator_pole_clipping():
    from aetheratlas.geo import geometry,project_geometry,seam_parts,CUTOFF,inverse_xy
    from shapely.geometry import LineString
    g=geometry({"type":"MultiPolygon","coordinates":[polygon(177,-19,179,-17)["coordinates"],polygon(-179,-18,-177,-16)["coordinates"]]})
    assert len(list(seam_parts(g)))==2
    assert len(list(project_geometry(g,"equal-earth")))==2
    pole=list(project_geometry(LineString([(20,80),(20,90)]),"mercator"))
    assert len(pole)==1
    assert inverse_xy(*pole[0].coords[-1],"mercator")[1]==pytest.approx(CUTOFF)


def test_exclusive_territories_shared_edge_subdivision(tmp_path):
    from aetheratlas.workspace import Workspace
    w=Workspace(create_example(tmp_path/"history","historical-snapshots",seconds=3))
    def collection(delta):
        return {"type":"FeatureCollection","features":[
            {"type":"Feature","id":"west","geometry":polygon(0,0,1,2)},
            {"type":"Feature","id":"east","geometry":{"type":"Polygon","coordinates":[[
                [1-delta,0],[2,0],[2,2],[1-delta,2],[1-delta,1],[1-delta,0]]]}}]}
    from aetheratlas.project import canonical
    _,rev=w.snapshot()
    atlas,rev=w.import_geojson(canonical(collection(0)),"neighbors","illustration","illustrative",rev)
    doc=atlas.project.model_dump(mode="json")
    vs=doc["scenes"][0]["layers"][1]["versions"]
    for i,(v,fid) in enumerate(zip(vs,("west","east"))):
        v.update(dataset="neighbors",feature_id=fid,entity_id=f"polity-{i}",valid_from=-10,valid_to=10)
    w.save(doc,rev)
    atlas,rev=w.import_geojson(canonical(collection(.01)),"overlap","illustration","illustrative",w.snapshot()[1])
    doc=atlas.project.model_dump(mode="json")
    for v in doc["scenes"][0]["layers"][1]["versions"]:
        v["dataset"]="overlap"
    with pytest.raises(AtlasError,match="exclusive historical territories overlap"):
        w.save(doc,rev)
