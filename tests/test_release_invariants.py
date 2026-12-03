import wave
import pytest
from aetheratlas.demo import create_example
from aetheratlas.geo import fit_camera
from aetheratlas.project import AtlasError
from aetheratlas.scene import Atlas
from aetheratlas.video import Cancellation,Cancelled,render_video,checked_video,purge_cache
from aetheratlas.workspace import Workspace

def tiny(root,frames=8):
    w=Workspace(create_example(root,seconds=1))
    a,rev=w.snapshot()
    doc=a.project.model_dump(mode="json")
    doc["settings"].update(width=640,height=360,frames=frames)
    doc["scenes"][0]["end_frame"]=frames
    for t in doc["scenes"][0]["tracks"]:
        t["keys"][-1]["frame"]=frames-1
    for o in doc["scenes"][0]["overlays"]:
        o["end_frame"]=frames
    return w,doc,rev

def test_audio_padding_resume_and_corrupt_chunk(tmp_path):
    w,doc,rev=tiny(tmp_path/"audio")
    path=w.root/"voice.wav"
    with wave.open(str(path),"wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(8000);f.writeframes(bytes(1600))
    doc["narration"]="voice.wav"
    a,rev=w.save(doc,rev)
    out,manifest=render_video(a,"native")
    info=checked_video(out,640,360,24,8)
    assert any(s["codec_type"]=="audio" for s in info["streams"])
    assert manifest["audio"]["sample_rate"]==48000
    out.with_suffix(".png").write_bytes(b"corrupt")
    with pytest.raises(AtlasError,match="output exists"):
        render_video(a,"native",resume=True)
    for path in (out,out.with_suffix(".segment.json"),out.with_suffix(".png"),out.with_suffix(".srt")):
        path.unlink()
    chunk=next((w.root/"cache/video").rglob("chunk-*.mp4"))
    chunk.write_bytes(b"corrupt")
    out,rec=render_video(a,"native",resume=True)
    checked_video(out,640,360,24,8)
    assert rec["frames"]==8 and rec["fingerprint"]==manifest["fingerprint"]
    assert purge_cache(w.root)>0 and out.exists()

def test_active_cancel(tmp_path):
    w,doc,rev=tiny(tmp_path/"cancel")
    a,_=w.save(doc,rev)
    class StopOnAttach(Cancellation):
        def attach(self,proc):
            super().attach(proc)
            self.cancel()
    with pytest.raises(Cancelled):
        render_video(a,"native",cancel=StopOnAttach())
    assert not list((w.root/"cache/video").rglob("*.part.mp4"))
    assert not list((w.root/"exports").glob("*.mp4"))

def test_portrait_and_rotated_fit(tmp_path):
    a=Atlas(create_example(tmp_path/"atlas",seconds=1))
    spec=a.project.scenes[0].map
    for width,height in [(960,540),(540,960)]:
        camera=fit_camera(spec,width,height,rotation=35)
        from aetheratlas.geo import project_xy
        for lon,lat in [(spec.extent[0],spec.extent[1]),(spec.extent[2],spec.extent[3])]:
            x,y=camera.forward(*project_xy(lon,lat,spec.projection,spec.central_meridian))
            assert camera.left-1e-7<=x<=camera.right+1e-7
            assert camera.top-1e-7<=y<=camera.bottom+1e-7

def test_cache_budget_rejects_bad_override(tmp_path):
    w,doc,rev=tiny(tmp_path/"cap")
    a,_=w.save(doc,rev)
    with pytest.raises(AtlasError,match="cache cap"):
        render_video(a,"native",cache_mib=1)


def test_publication_interruption_and_verified_resume(tmp_path,monkeypatch):
    from aetheratlas import video
    from aetheratlas.segment import read_segment
    w,doc,rev=tiny(tmp_path/"publish")
    a,_=w.save(doc,rev)
    real=video.atomic_write
    def interrupt(path,data,**kwargs):
        if path.name.endswith(".segment.json"):
            raise OSError("injected final manifest interruption")
        return real(path,data,**kwargs)
    with monkeypatch.context() as m:
        m.setattr(video,"atomic_write",interrupt)
        with pytest.raises(OSError,match="injected"):
            render_video(a,"native")
    out=next((w.root/"exports").glob("*.mp4"))
    assert not out.with_suffix(".segment.json").exists()
    assert list((w.root/"cache/video").rglob("publication.json"))
    original=video.file_sha(out)
    recovered,rec=render_video(a,"native",resume=True)
    assert recovered==out and video.file_sha(out)==original
    assert read_segment(out.with_suffix(".segment.json")).frames==8
    assert not list((w.root/"cache/video").rglob("publication.json"))
    with pytest.raises(AtlasError,match="frame/dimension/rate"):
        checked_video(out,640,360,24,7)


@pytest.mark.parametrize("relative",["data/CON.geojson","NUL","data/a. ","a?b","COM9.txt","a/../b","x\\y"])
def test_portable_path_rejection(tmp_path,relative):
    from aetheratlas.project import local_path
    with pytest.raises(AtlasError,match="unsafe"):
        local_path(tmp_path,relative,exists=False)


def test_atomic_disk_failure_preserves_previous_project(tmp_path,monkeypatch):
    from aetheratlas import project
    w,doc,rev=tiny(tmp_path/"disk")
    path=w.root/"project.json"
    old=path.read_bytes()
    replace=project.os.replace
    def fault(src,dst):
        if str(dst)==str(path):
            raise OSError("injected disk failure")
        return replace(src,dst)
    with monkeypatch.context() as m:
        m.setattr(project.os,"replace",fault)
        with pytest.raises(OSError,match="injected"):
            w.save(doc,rev)
    assert path.read_bytes()==old
    assert not list(w.root.glob(".atlas-*"))
    assert Workspace(w.root).snapshot()[1]==rev
