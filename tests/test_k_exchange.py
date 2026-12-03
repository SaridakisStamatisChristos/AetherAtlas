"""Producer/independent reader differential contract."""
import sys
from pathlib import Path
from fractions import Fraction
import json
import shutil
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"adapters"/"src"))
from atlas_exchange import load,frame_alignment,ExchangeError
from aetheratlas.exchange import plate,clip
from aetheratlas.demo import create_example
from aetheratlas.project import canonical,file_sha,AtlasError
from aetheratlas.video import render_video

def test_real_plate_roundtrip_and_exact_timeline(tmp_path):
    root=create_example(tmp_path/"map",seconds=1)
    p=tmp_path/"exchange"
    m=plate(root,p,frame=0,profile="draft",transparent=True,hold_frames=24)
    b=load(p)
    assert b.manifest==m and b.duration==1 and b.fps==24 and m["alpha"]
    assert frame_alignment(b,30,start_frame=20)["end_frame"]==50
    assert b.poster.name=="plate.png" and b.source_line().startswith("Sources:")
    assert file_sha(b.media)==m["files"]["plate.png"]["sha256"]
    with pytest.raises(AtlasError):plate(root,p,profile="draft")
    (p/"plate.svg").write_bytes(b"tamper")
    with pytest.raises(ExchangeError,match="digest"):load(p)

def test_fractional_hold_and_invalid_manifest(tmp_path):
    root=create_example(tmp_path/"map",seconds=1)
    p=tmp_path/"exchange";m=plate(root,p,profile="draft",hold_frames=1)
    b=load(p)
    with pytest.raises(ExchangeError,match="align"):frame_alignment(b,30)
    for k,v in [("frames",True),("duration",{"numerator":1,"denominator":30}),("source_ids",[]),("media","../escape.png")]:
        (p/"exchange.json").write_bytes(canonical({**m,k:v}))
        with pytest.raises(ExchangeError):load(p)

@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),reason="requires FFmpeg")
def test_real_clip_consumer_pts(tmp_path):
    root=create_example(tmp_path/"map",seconds=1)
    output,m=render_video(root,"low")
    manifest=output.with_suffix(".segment.json")
    out=tmp_path/"bundle";r=clip(manifest,out);b=load(out)
    assert b.duration==1 and r["frames"]==24 and r["alpha"] is False
    assert frame_alignment(b,24,start_frame=7)["end_frame"]==31
    with pytest.raises(ExchangeError,match="FPS mismatch"):frame_alignment(b,30)
