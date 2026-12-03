import pytest
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.subtitles import import_captions
from aetheratlas.timeline import split_project
from aetheratlas.video import captions
from aetheratlas.project import AtlasError

def test_srt_frame_boundaries_and_cross_scene(tmp_path):
    p=Atlas(create_example(tmp_path/"srt",seconds=2)).project
    p=split_project(p,"opening",24,"second")
    raw=b"1\n00:00:00,500 --> 00:00:01,500\nActual caption\n"
    with pytest.raises(AtlasError,match="explicitly replace"):
        import_captions(p,raw,"illustration")
    q=import_captions(p,raw,"illustration",replace=True)
    intervals=[(o.start_frame,o.end_frame,o.text) for s in q.scenes for o in s.overlays if o.type=="caption"]
    assert intervals==[(12,24,"Actual caption"),(24,36,"Actual caption")]
    assert b"00:00:00,500 --> 00:00:01,000" in captions(q)
    assert b"00:00:01,000 --> 00:00:01,500" in captions(q)
    r=import_captions(q,captions(q),"illustration",replace=True)
    assert [(o.start_frame,o.end_frame) for s in r.scenes for o in s.overlays if o.type=="caption"]==[(12,24),(24,36)]

@pytest.mark.parametrize("raw",[b"1\n00:00:00,001 --> 00:00:00,002\nx",b"1\n00:00:00,000 --> 00:00:03,000\nx",b"not srt",b"1\n00:00:00,000 --> 00:00:01,000\nx\n\n2\n00:00:00,500 --> 00:00:01,000\ny"])
def test_srt_rejects_bad_intervals(tmp_path,raw):
    p=Atlas(create_example(tmp_path/"bad",seconds=1)).project
    with pytest.raises(AtlasError):
        import_captions(p,raw,"illustration",replace=True)
