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
