import math
from pathlib import Path
import json
from io import BytesIO

import pytest
from PIL import Image

from aetheratlas.extensions import project_points,render_component,component_elements,convert
from aetheratlas.project import AtlasError,sha
from aetheratlas.demo import create_example
from aetheratlas.cli import main
from test_l_extensions import package


def example(name):
    return Path("examples/extensions",name).read_text(encoding="utf-8")


def test_projection_roundtrip_and_cli(tmp_path):
    manifest,digest=package(tmp_path,example("equirectangular.py"),capability="projection")
    points=[[-180.,-90.],[0.,0.],[23.7275,37.9838],[180.,90.]]
    projected=project_points(manifest,digest,points)
    assert projected["coordinates"][1]==[0,0]
    assert projected["coordinates"][2][0]==pytest.approx(6371007.1809*math.radians(23.7275))
    # Endpoints can round a few ulps outside the strict inverse domain.
    middle=points[1:3]
    coords=project_points(manifest,digest,middle)["coordinates"]
    inverse=project_points(manifest,digest,coords,direction="inverse")
    for a,b in zip(middle,inverse["coordinates"]):
        assert a==pytest.approx(b,abs=1e-10)
    path=tmp_path/"points.json"
    path.write_text(json.dumps(middle),encoding="utf-8")
    out=tmp_path/"projected.json"
    assert main(["extension","project",str(manifest),str(path),"--approved-sha256",digest,"--out",str(out)])==0
    assert json.loads(out.read_bytes())["coordinates"]==coords
    with pytest.raises(AtlasError,match="capability mismatch"):
        convert(manifest,digest,b"")
    with pytest.raises(AtlasError,match="domain"):
        project_points(manifest,digest,[[181,0]])


def test_overlay_actual_png(tmp_path):
    root=create_example(tmp_path/"map",seconds=1)
    manifest,digest=package(tmp_path,example("frame_label.py"),capability="render-component")
    png,proof=render_component(manifest,digest,root,0,"low")
    image=Image.open(BytesIO(png)).convert("RGBA")
    assert image.getpixel((11,11))==(37,54,74,255)
    assert image.getpixel((0,0))[3]==0
    assert proof["overlay_png_sha256"]==sha(png)
    output=tmp_path/"overlay.png"
    assert main(["extension","overlay",str(manifest),str(root),"--approved-sha256",digest,
                 "--profile","low","--out",str(output)])==0
    assert output.read_bytes()==png
    assert json.loads(output.with_suffix(".png.json").read_bytes())==proof


@pytest.mark.parametrize("value",[
    {"elements":[{"kind":"svg","raw":"<script/>"}]},
    {"elements":[{"kind":"rect","x":0,"y":0,"width":1000,"height":1,"fill":"#ffffff"}]},
    {"elements":[{"kind":"circle","x":0,"y":0,"radius":2,"fill":"#ffffff"}]},
    {"elements":[{"kind":"rect","x":0,"y":0,"width":1,"height":1,"fill":"url(https://example.com)"}]},
    {"elements":[{"kind":"line","x1":0,"y1":0,"x2":10,"y2":10,"width":True,"stroke":"#ffffff"}]},
])
def test_bad_primitives(value):
    with pytest.raises(AtlasError):
        component_elements(value,640,360)


def test_projection_count_mismatch(tmp_path):
    manifest,digest=package(tmp_path,"print('{\\\"coordinates\\\":[[0,0]]}')",capability="projection")
    with pytest.raises(AtlasError,match="coordinate count"):
        project_points(manifest,digest,[[0,0],[1,1]])
