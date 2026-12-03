import math
import pytest
from shapely.geometry import LineString,Point
from aetheratlas.geo import project_xy,inverse_xy,projection_key,local_distortion,project_geometry,AUTHALIC_RADIUS
from aetheratlas.project import MapSpec,AtlasError
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas

@pytest.mark.parametrize("kind,expected",[
    ("albers",(2445257.9942287323,931461.5644968164)),
    ("lambert-conformal",(2444345.1906763776,910898.4162319757)),
    ("robinson",(2612095.954698802,4276351.583838239)),
    ("orthographic",(2440237.323999775,4095204.477106488))])
def test_projection_reference_and_roundtrip(kind,expected):
    spec=MapSpec(projection=kind,extent=[-40.,20.,40.,60.])
    key=projection_key(spec)
    xy=project_xy(30,40,key)
    assert xy==pytest.approx(expected,abs=.02)
    assert inverse_xy(*xy,key)==pytest.approx((30,40),abs=1e-6)
    d=local_distortion(30,40,key)
    assert d["east_scale"]>0 and d["north_scale"]>0
    if kind=="albers":
        assert d["area_scale"]==pytest.approx(1,rel=1e-6)
    if kind=="lambert-conformal":
        assert d["east_scale"]==pytest.approx(d["north_scale"],rel=1e-6)

def test_orthographic_visible_hemisphere():
    assert not list(project_geometry(Point(110,0),"orthographic"))
    line=list(project_geometry(LineString([(70,0),(110,0)]),"orthographic"))
    assert len(line)==1
    assert line[0].coords[-1]==pytest.approx((AUTHALIC_RADIUS,0),abs=.001)
    with pytest.raises(AtlasError):
        project_xy(110,0,"orthographic")
    with pytest.raises(AtlasError):
        inverse_xy(2*AUTHALIC_RADIUS,0,"orthographic")

@pytest.mark.parametrize("params",[{"lat_1":20.,"lat_2":-20.},{"lat_0":90.},{"epsg":4326.}])
def test_invalid_params(params):
    with pytest.raises(ValueError):
        MapSpec(projection="albers",extent=[0.,20.,50.,50.],projection_parameters=params)

@pytest.mark.parametrize("kind",["albers","lambert-conformal","robinson","orthographic"])
def test_projection_render(tmp_path,kind):
    a=Atlas(create_example(tmp_path/"atlas",seconds=1))
    raw=a.project.model_dump(mode="json")
    raw["scenes"][0]["map"]["projection"]=kind
    q=Atlas(a.root,raw).compile(0,"draft")
    assert q.metadata["projection"]==kind
    assert q.metadata["local_distortion"] is not None
    assert b"<svg" in q.display.svg()
