import math
import numpy as np
import pytest
from aetheratlas.globe import basis,project,inverse,arc,visible_runs,sphere_image,globe_elements
from aetheratlas.cinematic_camera import CameraTrack,sample
from aetheratlas.project import AtlasError

@pytest.mark.parametrize("lon,lat,roll",[(0,0,0),(179,70,25),(-90,-90,90),(23,38,-180)])
def test_camera_orthonormal_center_and_inverse(lon,lat,roll):
    c=basis(lon,lat,roll)
    assert np.allclose(c@c.T,np.eye(3),atol=1e-14)
    assert np.allclose(project(lon,lat,c),[0,0,1],atol=1e-14)
    x,y=.3,-.4
    a,b=inverse(x,y,c)
    assert np.allclose(project(a,b,c),[x,y,math.sqrt(.75)],atol=1e-13)
    with pytest.raises(AtlasError):inverse(1.1,0,c)

def test_limb_and_antipodes():
    p=arc([0.,0.],[120.,0.])@basis(0,0).T
    runs=visible_runs(p)
    assert len(runs)==1 and np.allclose(runs[0][-1],[1,0],atol=1e-12)
    assert not visible_runs(arc([110.,0.],[170.,0.])@basis(0,0).T)
    with pytest.raises(AtlasError):arc([0.,0.],[180.,0.])
    _,m=globe_elements(100,100,80,0.,0.,markers=[{"id":"near","coordinates":[0.,0.]},{"id":"far","coordinates":[180.,0.]}],resolution=64)
    assert m["visible_markers"]==["near"]

def test_raster_determinism():
    c=basis(0,0)
    a=sphere_image(128,c)
    assert a.shape==(128,128,4) and a[0,0,3]==0 and a[64,64,3]==255
    assert np.array_equal(a,sphere_image(128,c))
    assert not np.array_equal(a,sphere_image(128,basis(90,20)))

def test_spline_frame_endpoints_and_wrap():
    t=CameraTrack(keys=[{"frame":0,"longitude":170.,"latitude":0.,"zoom":1.},{"frame":10,"longitude":-170.,"latitude":30.,"zoom":2.},{"frame":20,"longitude":-150.,"latitude":20.,"zoom":1.}])
    assert sample(t,0)["longitude"]==170 and sample(t,10)["longitude"]==-170
    assert abs(abs(sample(t,5)["longitude"])-180)<5
    assert all(0<=sample(t,i)["latitude"]<=30 for i in range(21))
    assert sample(t,20)["zoom"]==1
    assert [sample(t,i) for i in range(21)]==list(reversed([sample(t,i) for i in range(20,-1,-1)]))
    t.keys[1].easing="cut"
    assert sample(t,9)==sample(t,0)


def test_close_city_labels_do_not_overlap():
    markers=[{"id":str(i),"coordinates":[i*.2,0.],"label":"Nearby city "+str(i)} for i in range(7)]
    _,m=globe_elements(220,220,180,0.,0.,markers=markers,resolution=128)
    assert len(m["visible_markers"])==7
    assert len(m["marker_labels"])>=1
    assert len(m["marker_labels"])+len(m["hidden_labels"])==7
    for i,a in enumerate(m["marker_labels"]):
        for b in m["marker_labels"][i+1:]:
            p,q=a["box"],b["box"]
            assert not(p[0]<q[2] and q[0]<p[2] and p[1]<q[3] and q[1]<p[3])
    assert not np.array_equal(sphere_image(64,basis(0,0)),sphere_image(64,basis(0,0),"engraved"))
