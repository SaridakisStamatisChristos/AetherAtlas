import math
import random

import pytest
from shapely.geometry import LineString,Polygon,MultiLineString,GeometryCollection,Point

from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.project import AtlasError,canonical
from aetheratlas.render import (coords_path_reference,coords_path_array,coords_path,
                                geometry_path,path_backend,render_frame)


@pytest.mark.parametrize("size",[2,63,64,65,1000])
@pytest.mark.parametrize("closed",[False,True])
def test_serialization_exact(size,closed):
    rng=random.Random(822)
    edge=[-0.,0.,-.000049999,.00005,-.00005,1.23445,-1.23445,1e100,-1e100,1e-300]
    points=[(rng.choice(edge) if i%3==0 else rng.uniform(-1e6,1e6),
             rng.choice(edge) if i%5==0 else rng.uniform(-1e6,1e6)) for i in range(size)]
    seq=LineString(points).coords
    assert coords_path_array(seq,closed)==coords_path_reference(seq,closed)


def test_generic_fallback_and_nonfinite():
    for seq in ([],[(1,2)],[(1.,-0.),(2.,3.)]):
        assert coords_path_array(seq)==coords_path_reference(seq)
    with pytest.raises(AtlasError,match="nonfinite"):
        coords_path_array([(math.inf,0.)])
    with pytest.raises(AtlasError,match="unknown"):
        with path_backend("invalid"):
            pass
    with path_backend("reference"):
        ref=coords_path([(1,2)])
        with path_backend("array"):
            assert coords_path([(1,2)])==ref
        assert coords_path([(1,2)])==ref


def test_complex_geometry_and_real_frames(tmp_path):
    ring=[(math.cos(i*2*math.pi/128),math.sin(i*2*math.pi/128)) for i in range(128)]
    g=GeometryCollection([Polygon(ring,holes=[[(x*.5,y*.5) for x,y in ring]]),
                          MultiLineString([ring,[(2,2),(3,3)]]),Point(0,0)])
    root=create_example(tmp_path/"map",seconds=1)
    results={}
    for backend in ("reference","array"):
        with path_backend(backend):
            atlas=Atlas(root)
            results[backend]=[geometry_path(g)]
            for frame in (0,12,23):
                scene=atlas.compile(frame,"draft")
                results[backend].append((scene.display.svg(),render_frame(scene.display),canonical(scene.metadata)))
    assert results["reference"]==results["array"]
