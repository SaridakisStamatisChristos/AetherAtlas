import math
from pathlib import Path
import pytest
from hypothesis import given, settings, strategies as st
from shapely.geometry import Point, LineString
from aetheratlas.geo import geometry, project_geometry, project_xy, inverse_xy, seam_parts, projected_coords, transformers
from aetheratlas.history import camera_center
from aetheratlas.project import AtlasError, Project, read_json
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.workspace import Workspace

@given(st.floats(-179,179,allow_nan=False,allow_infinity=False),st.floats(-80,80,allow_nan=False,allow_infinity=False))
@settings(max_examples=40,deadline=None)
def test_projection_roundtrip(lon,lat):
    for kind in ("equirectangular","mercator","equal-earth"):
        assert inverse_xy(*project_xy(lon,lat,kind),kind)==pytest.approx((lon,lat),abs=1e-7)

def test_seam_point_single_and_adaptive():
    assert len(list(seam_parts(Point(180,0))))==1
    coords=[(-20,25),(80,70)]
    proj=transformers("equal-earth")[0].transform
    loose=projected_coords(coords,proj,5000)
    tight=projected_coords(coords,proj,10)
    assert len(tight)>len(loose)
    rev=projected_coords(list(reversed(coords)),proj,10)
    assert len(rev)==len(tight)
    for a,b in zip(tight,reversed(rev)):
        assert a==pytest.approx(b,abs=1e-6)
    line=LineString(tight)
    for i in range(1001):
        u=i/1000
        pt=Point(proj(-20+100*u,25+45*u))
        assert line.distance(pt)<=10.5

@pytest.mark.parametrize("raw",[
 {"type":"LineString","coordinates":[[1,2]]},
 {"type":"Polygon","coordinates":[None]},
 {"type":"Point","coordinates":[True,0]},
 {"type":"MultiPolygon","coordinates":[None]},
 {"type":"LineString","coordinates":[[0,0],[180,0]]}])
def test_bad_geometry(raw):
    with pytest.raises(AtlasError):
        geometry(raw)

def test_projected_camera_and_provenance(tmp_path):
    root=create_example(tmp_path/"atlas","data-atlas",seconds=1)
    doc=read_json(root/"project.json")
    doc["scenes"][0]["map"]["projection"]="equal-earth"
    doc["scenes"][0]["tracks"]=[
        {"target":"camera.center_lon","keys":[{"frame":0,"value":10.},{"frame":20,"value":30.}]},
        {"target":"camera.center_lat","keys":[{"frame":0,"value":30.},{"frame":20,"value":45.}]}]
    p=Project.model_validate(doc)
    a=project_xy(10,30,"equal-earth")
    b=project_xy(30,45,"equal-earth")
    assert camera_center(p.scenes[0],10)==pytest.approx(tuple((x+y)/2 for x,y in zip(a,b)))
    doc["scenes"][0]["layers"][-1]["status"]="documented"
    with pytest.raises(ValueError,match="illustrative dataset"):
        Project.model_validate(doc)

def test_unsafe_text_and_audio(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    doc=read_json(root/"project.json")
    doc["title"]="bad\x01text"
    with pytest.raises(ValueError,match="invalid XML"):
        Project.model_validate(doc)
    doc=read_json(root/"project.json")
    (root/"fake.wav").write_text("http://example.org/playlist")
    doc["narration"]="fake.wav"
    with pytest.raises(AtlasError,match="header"):
        Atlas(root,doc)

def test_symlink_escape_on_refresh(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    w=Workspace(root)
    elsewhere=tmp_path/"outside.json"
    elsewhere.write_bytes((root/"project.json").read_bytes())
    (root/"project.json").unlink()
    try:
        (root/"project.json").symlink_to(elsewhere)
    except OSError:
        pytest.skip("platform denies symlink creation")
    with pytest.raises(AtlasError,match="escapes"):
        w.snapshot()
