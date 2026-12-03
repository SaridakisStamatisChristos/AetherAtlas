import json
import math
from pathlib import Path

import pytest
from shapely.geometry import Point, box

from aetheratlas.geo import geometry, seam_parts, project_xy, inverse_xy, route_progress, project_geometry
from aetheratlas.history import year_text, active, class_index, symbol_radius, evaluate
from aetheratlas.project import AtlasError, check_assets, local_path, read_json, Track, Version
from aetheratlas.demo import create_example, EXAMPLES
from aetheratlas.scene import Atlas
from aetheratlas.render import render_frame, font_supported, DisplayList, rect, path


def test_seam_hole_and_area():
    g=geometry({"type":"Polygon","coordinates":[[[170,-20],[-170,-20],[-170,20],[170,20],[170,-20]],
                   [[175,-10],[175,10],[-175,10],[-175,-10],[175,-10]]]})
    pieces=list(seam_parts(g))
    assert len(pieces)==2
    assert sum(p.area for p in pieces)==pytest.approx(600)
    assert not any(p.covers(Point(178,0)) or p.covers(Point(-178,0)) for p in pieces)
    assert any(p.covers(Point(172,0)) for p in pieces)


def test_projection_reference():
    x,y=project_xy(1,0,"mercator")
    assert x==pytest.approx(111319.490793,abs=.00001)
    assert y==0
    for kind in ("equirectangular","mercator","equal-earth"):
        a,b=project_xy(23.7,37.9,kind)
        assert inverse_xy(a,b,kind)==pytest.approx((23.7,37.9),abs=1e-7)
    with pytest.raises(AtlasError):
        project_xy(0,90,"mercator")


def test_geodesic_reference():
    pts,dist=route_progress([[0,0],[1,0]],.5)
    assert dist==pytest.approx(111319.490793,abs=.001)
    assert pts[-1]==pytest.approx((.5,0),abs=1e-8)
    pts,dist=route_progress([[179,0],[-179,0]],1)
    assert pts[-1]==(-179,0)
    assert dist==pytest.approx(222638.981586,abs=.001)
    with pytest.raises(AtlasError):
        route_progress([[0,0],[180,0]],.5)


def test_chronology_and_thematic():
    assert year_text(0)=="1 BCE" and year_text(-1)=="2 BCE" and year_text(1)=="1 CE"
    v=Version(entity_id="a",version_id="b",dataset="d",feature_id="f",valid_from=0,valid_to=1,status="illustrative",source_ids=["s"])
    assert active([v],0)==[v] and active([v],1)==[] and active([v],-1)==[]
    assert class_index(None,[0,1,2]) is None
    assert class_index(0,[0,1,2])==0 and class_index(1,[0,1,2])==1 and class_index(2,[0,1,2])==1
    assert symbol_radius(1,4,10)==5
    with pytest.raises(AtlasError):
        symbol_radius(-1,4,10)
    t=Track.model_validate({"target":"camera.zoom","keys":[{"frame":0,"value":1.0},{"frame":10,"value":4.0}]})
    assert evaluate(t,5)==pytest.approx(2)


def test_invalid_input(tmp_path):
    p=tmp_path/"a.json"
    p.write_text('{"a":1,"a":2}')
    with pytest.raises(AtlasError):
        read_json(p)
    with pytest.raises(AtlasError):
        local_path(tmp_path,"../outside",exists=False)
    with pytest.raises(AtlasError):
        geometry({"type":"Polygon","coordinates":[[[0,0],[1,1],[0,1],[1,0],[0,0]]]})
    with pytest.raises(AtlasError):
        geometry({"type":"Point","coordinates":[91,181]})


def test_assets_and_fonts():
    assert len(check_assets())>=4
    assert font_supported("Αθήνα • Rome","sans")
    assert font_supported("Αθήνα","serif")


@pytest.mark.parametrize("name",EXAMPLES)
def test_examples(tmp_path,name):
    root=create_example(tmp_path/name,name,seconds=1)
    atlas=Atlas(root)
    f=atlas.compile(12,"draft")
    svg=render_frame(f.display,"svg")
    assert b"<svg" in svg and b"Natural Earth" in svg
    assert atlas.compile(0,"draft").display.svg()!=b""
    assert atlas.compile(12,"draft").display.svg()==svg
    png=render_frame(f.display,"png")
    assert png.startswith(b"\x89PNG\r\n\x1a\n")


def test_skia_evenodd():
    from PIL import Image
    from io import BytesIO
    display=DisplayList(100,100,"hole",(),(rect(0,0,100,100,"#ffffff"),path("M10 10L90 10L90 90L10 90ZM30 30L70 30L70 70L30 70Z",fill="#ff0000")))
    im=Image.open(BytesIO(render_frame(display))).convert("RGB")
    assert im.getpixel((20,20))==(255,0,0)
    assert im.getpixel((50,50))==(255,255,255)
