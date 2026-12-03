import math
import numpy as np
import pytest
from aetheratlas.digitize import Scan,Control,PixelRegion,fit_scan,region_geometry,snap_rings,overlap_warnings,probe_scan
from aetheratlas.project import AtlasError
from aetheratlas.geo import geometry

def scan(method="affine",bad=False):
    points=[[0.,0.],[100.,0.],[100.,80.],[0.,80.],[40.,30.]]
    def target(x,y):
        if method=="affine":
            return [20+.01*x+.002*y,40-.001*x-.01*y]
        return [(20+.03*x+.002*y)/(1+.001*x+.0001*y),(40+.01*x-.01*y)/(1+.001*x+.0001*y)]
    if bad:
        points=[[0.,0.],[20.,0.],[40.,0.],[60.,0.],[80.,0.]]
    return Scan(id="scan",title="Original fixture",source_id="source",rights_attestation="Original test pixels",rights_confirmed=True,
        sha256="0"*64,format="PNG",width=100,height=80,method=method,
        controls=[Control(id=f"p{i}",pixel=p,lonlat=target(*p),holdout=i==4,source_ids=["source"]) for i,p in enumerate(points)])

@pytest.mark.parametrize("method",["affine","projective"])
def test_reference_and_holdout(method):
    s=scan(method)
    f=fit_scan(s)
    assert f["fit"]["count"]==4 and f["holdout"]["count"]==1
    assert f["holdout"]["rmse_metres"]<1e-5
    assert f["fit"]["max_metres"]<1e-5
    s.controls[-1].lonlat[0]+=.001
    g=fit_scan(s)
    assert np.array_equal(f["matrix"],g["matrix"])
    assert g["holdout"]["max_metres"]>50
    with pytest.raises(AtlasError,match="ill-conditioned"):
        fit_scan(scan(method,bad=True))

def region(id,x=0):
    return PixelRegion(id=id,scan_id="scan",title=id,rings=[
        [[x+10.,10.],[x+40.,10.],[x+40.,40.],[x+10.,40.],[x+10.,10.]],
        [[x+20.,20.],[x+25.,20.],[x+25.,25.],[x+20.,25.],[x+20.,20.]]])

def test_holes_snapping_and_overlap():
    s=scan()
    a=region("a")
    geo=geometry(region_geometry(a,s))
    assert len(geo.interiors)==1 and geo.is_valid
    # determinant of affine = -.000098 deg²/pixel²
    assert geo.area==pytest.approx((900-25)*.000098,abs=1e-9)
    b=region("b",.4)
    assert snap_rings(b.rings,[a],.5)==a.rings
    assert overlap_warnings([a,b])[0]["overlap_pixel2"]>0
    with pytest.raises(ValueError):
        PixelRegion(id="bad",scan_id="scan",title="bad",rings=[[[0.,0.],[10.,10.],[0.,10.],[10.,0.],[0.,0.]]])
    with pytest.raises(AtlasError):
        region_geometry(region("outside",100),s)

def test_scan_bytes():
    from PIL import Image
    from io import BytesIO
    out=BytesIO()
    Image.new("RGB",(100,80),"white").save(out,format="PNG")
    assert probe_scan(out.getvalue())==("PNG",100,80)
    with pytest.raises(AtlasError):
        probe_scan(b"<svg/>")
