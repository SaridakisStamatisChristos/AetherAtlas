import numpy as np
import pytest
from aetheratlas.relief import relief
from aetheratlas.project import AtlasError

def test_flat_hill_exaggeration_and_clipping():
    y,x=np.mgrid[-1:1:17j,-1:1:17j]
    hill=150*np.exp(-4*(x*x+y*y))
    flat,_,m=relief(hill,100.,100.,256,192,exaggeration=0.)
    raised,depth,n=relief(hill,100.,100.,256,192,exaggeration=3.)
    assert n["height_range_m"]==m["height_range_m"]
    assert n["exaggeration"]==3 and n["visible_pixels"]>0
    assert not np.array_equal(flat,raised)
    assert np.array_equal(raised[:,:,3]>0,np.isfinite(depth))
    clipped,_,meta=relief(hill,100.,100.,256,192,near=4.,far=5.)
    assert meta["visible_pixels"]==0 and not clipped.any()
    repeat,_,_=relief(hill,100.,100.,256,192,exaggeration=3.)
    assert np.array_equal(raised,repeat)

def test_nodata_and_low_memory_bounds():
    z=np.zeros((5,5));z[2,2]=np.nan
    a,_,m=relief(z,100.,100.,128,128,elevation=90.)
    assert m["valid_samples"]==24 and a[:,:,3].max()==255
    assert a[70,64,3]==0
    b,_,_=relief(np.full((3,3),np.nan),1.,1.,64,64)
    assert not b.any()
    with pytest.raises(AtlasError):relief(np.zeros((130,130)),1.,1.,64,64)


@pytest.mark.parametrize("azimuth",[0.,45.,90.,180.,270.,315.])
def test_world_height_projects_upward(azimuth):
    # Independent orientation oracle: from an elevated camera, increasing
    # height at fixed x/y must increase screen-up and decrease viewer depth.
    from aetheratlas.relief import camera_basis
    c=camera_basis(azimuth,35.)
    delta=c@np.array([0.,0.,1.])
    assert np.allclose(c@c.T,np.eye(3),atol=1e-14)
    assert np.linalg.det(c)==pytest.approx(1.,abs=1e-14)
    assert delta[1]==pytest.approx(np.cos(np.radians(35.)))
    assert delta[2]==pytest.approx(np.sin(np.radians(35.)))
