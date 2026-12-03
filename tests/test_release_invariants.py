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
