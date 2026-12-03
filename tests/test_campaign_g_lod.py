import math
import pytest
from shapely.geometry import Polygon,box,Point
from shapely.ops import unary_union
from shapely import coverage_is_valid
from aetheratlas.lod import generalize,SpatialRows,lod_bucket
from aetheratlas.project import AtlasError
from aetheratlas.geo import geometry,project_geometry,project_xy
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas

def test_index_matches_linear_order():
    rows=tuple((str(i),"",(box(i,0,i+.9,1),)) for i in range(10))
    assert [f for f,_,_ in SpatialRows(rows).query((2.5,-1,5.5,2))]==["2","3","4","5"]

def test_coverage_shared_arc_and_enclave():
    seam=[(2+.05*math.sin(i),i/10) for i in range(21)]
    left=Polygon([(0,0),*seam,(0,2),(0,0)],holes=[[(.3,.3),(.8,.3),(.8,.8),(.3,.8),(.3,.3)]])
    right=Polygon([seam[0],(4,0),(4,2),*seam[::-1]])
    enclave=box(.3,.3,.8,.8)
    island=box(10,10,10.05,10.05)
    original=[left,right,enclave,island]
    assert coverage_is_valid(original)
    rows=tuple((str(i),"",(g,)) for i,g in enumerate(original))
    out=[gs[0] for _,_,gs in generalize(rows,.1,True)]
    assert coverage_is_valid(out)
    assert unary_union(original).equals(unary_union(out))
    assert len(out[0].interiors)==1 and out[3].equals(island)
    assert all(a.hausdorff_distance(b)<=.1 for a,b in zip(original,out))

def test_disjoint_island():
    g=Point(0,0).buffer(10,quad_segs=64)
    island=box(20,0,20.01,.01)
    rows=(("large","",(g,)),("island","",(island,)))
    out=generalize(rows,.1)
    assert len(out)==2
    assert len(out[0][2][0].exterior.coords)<len(g.exterior.coords)
    assert out[1][2][0].area>0

def test_affine_projection_and_explicit_lod(tmp_path):
    p=geometry({"type":"Polygon","coordinates":[[[0,0],[4,0],[4,3],[0,3],[0,0]]]})
    q=next(project_geometry(p,"equirectangular",tolerance=.001))
    assert len(q.exterior.coords)==5
    assert q.area==pytest.approx(project_xy(4,3,"equirectangular")[0]*project_xy(4,3,"equirectangular")[1])
    a=Atlas(create_example(tmp_path/"atlas",seconds=1))
    first=a.compile(0,"draft")
    assert a.compile(0,"draft",lod_pixels=0).display.svg()==first.display.svg()
    lod=a.compile(0,"draft",lod_pixels=.5)
    assert 0<lod.metadata["lod_projected_metres"]*lod.camera.scale<=.5
    assert a.compile(0,"draft").display.svg()==first.display.svg()
    with pytest.raises(AtlasError):
        lod_bucket(3,1)
