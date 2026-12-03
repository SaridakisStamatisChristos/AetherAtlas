import io
import numpy as np
import pytest
from PIL import Image
from aetheratlas.cinema_demo import create_demo
from aetheratlas.cinematic import Cinema,CinemaStore,Film,dimensions
from aetheratlas.render import render_frame
from aetheratlas.project import file_sha,canonical,AtlasError
from aetheratlas.workspace import RevisionConflict

def png(d):
    return np.array(Image.open(io.BytesIO(render_frame(d))).convert("RGBA"))

def test_real_globe_relief_archive_and_plate(tmp_path):
    root=tmp_path/"demo";film,rev=create_demo(root,seconds=1)
    original=file_sha(root/"project.json")
    c=Cinema(root)
    a,meta=c.compile(0,"draft")
    assert a.width==960 and a.height==540
    assert b"data:image/png;base64," in a.svg() and b"xmlns:xlink" in a.svg()
    im=png(a)
    # Interior raster actually rendered, not merely graticules/rim.
    pixels=im[210:330,425:535,:3].reshape(-1,3)
    assert len(np.unique(pixels,axis=0))>100
    assert meta["model"]=="authalic sphere"
    b,_=c.compile(23,"draft");assert not np.array_equal(im,png(b))
    d,md=c.compile(24,"draft")
    assert md["terrain"]["unit"]=="m" and md["visible_pixels"]>100
    assert len(np.unique(png(d)[160:410,120:840,:3].reshape(-1,3),axis=0))>100
    e,m=c.compile(48,"draft");assert "not authentic archive" in m["artwork"]
    f,m=c.compile(72,"draft");assert m["base_frame"]==0 and m["kind"]=="plate"
    assert png(f).shape==(540,960,4)
    assert c.compile(0,"4k")[0].width==3840
    assert c.compile(23,"draft")[0].svg()==b.svg()
    assert file_sha(root/"project.json")==original
    assert CinemaStore(root).snapshot()[1]==rev
    with pytest.raises(RevisionConflict):CinemaStore(root).save(film,"stale")
    with pytest.raises(AtlasError):c.compile(96)

def test_portrait_and_archive_variants(tmp_path):
    root=tmp_path/"portrait";film,rev=create_demo(root,seconds=1,portrait=True)
    s=film.chapters[1].shots[0]
    for style in ["document-stack","photo-frame","timeline","engraved-route"]:
        s.archive_style=style;s.overlay_motion_blur=0
        c=Cinema(root,film)
        d,m=c.compile(52,"draft",transparent=True)
        assert (d.width,d.height)==(540,960)
        assert m["archive_style"]==style and m["transparent"]
        a=png(d)
        assert a[0,0,3]==0 and a[:,:,3].max()==255

def test_photo_hash_and_terrain_manifest(tmp_path):
    root=tmp_path/"demo";film,_=create_demo(root,seconds=1)
    s=film.chapters[0].shots[1]
    s.terrain.manifest_sha256="0"*64
    with pytest.raises(AtlasError,match="terrain manifest hash"):Cinema(root,film)
