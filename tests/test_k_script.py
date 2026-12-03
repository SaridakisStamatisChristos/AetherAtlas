import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"adapters"/"src"))
from atlas_exchange import load
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.script_plan import read_script,lint,batch
from aetheratlas.project import file_sha

def script(root):
    c=Atlas(root).compile(0,"draft")
    feature=next(iter(c.picks)).feature
    source=c.metadata["source_ids"][0]
    return {"schema_version":1,"id":"draft","title":"A map study","fps":24,"frames":48,
        "beats":[{"id":"a","start_frame":0,"end_frame":24,"source_frame":0,"caption":"A map view","narration":"Illustrative geographic context.",
            "source_ids":[source],"feature_ids":[feature],"status":"illustrative"},
            {"id":"b","start_frame":24,"end_frame":48,"source_frame":0,"caption":"A second beat","narration":"",
            "source_ids":[source],"status":"illustrative"}]}

def test_script_batch_and_v0_migration(tmp_path):
    root=create_example(tmp_path/"w",seconds=1)
    original=file_sha(root/"project.json")
    doc=script(root);s=read_script(doc)
    legacy={**doc,"schema_version":0,"shots":doc["beats"]};del legacy["beats"]
    assert read_script(legacy)==s
    a=lint(root,s);assert a["warnings"][0]["beat"]=="b"
    b=batch(root,s,tmp_path/"out")
    assert b["frames"]==48 and len(b["bundles"])==2
    for i,r in enumerate(b["bundles"]):
        p=tmp_path/"out"/r["bundle"]
        assert load(p).manifest["frames"]==24
        assert file_sha(p/"exchange.json")==r["manifest_sha256"]
    assert file_sha(root/"project.json")==original

@pytest.mark.parametrize("key,value",[("source_ids",["not-a-source"]),("feature_ids",["not-a-feature"]),("source_frame",999),("year",9999)])
def test_bad_script_reference(tmp_path,key,value):
    root=create_example(tmp_path/"w",seconds=1);d=script(root);d["beats"][0][key]=value
    with pytest.raises(ValueError):lint(root,read_script(d))

def test_script_rejects_gaps_and_forward_chronology(tmp_path):
    root=create_example(tmp_path/"w",seconds=1);d=script(root);d["beats"][1]["start_frame"]=25
    with pytest.raises(ValueError,match="partition"):read_script(d)
    d=script(root);d["chronology"]="forward";d["beats"][0]["year"]=100;d["beats"][1]["year"]=99
    with pytest.raises(ValueError,match="regresses"):read_script(d)


def test_script_to_real_movie_without_mutating_workspace(tmp_path):
    import shutil
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):pytest.skip("FFmpeg required")
    from aetheratlas.script_plan import movie
    from aetheratlas.exchange import clip
    from aetheratlas.video import checked_video
    root=create_example(tmp_path/"w",seconds=1);original=file_sha(root/"project.json")
    s=read_script(script(root));out=tmp_path/"film"
    result=movie(root,s,out,profile="low",resume=True)
    assert result["frames"]==48 and [x["output_start"] for x in result["shots"]]==[0,24]
    checked_video(out/"film.mp4",640,360,24,48)
    b=tmp_path/"clip";clip(out/"manifest.json",b,cinematic=True)
    assert load(b).manifest["frames"]==48
    assert file_sha(root/"project.json")==original and not (root/"cinema.json").exists()
