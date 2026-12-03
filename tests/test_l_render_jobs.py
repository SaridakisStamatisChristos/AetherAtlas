from pathlib import Path
import pytest

from aetheratlas.demo import create_example
from aetheratlas.project import AtlasError,canonical,sha
from aetheratlas.render_jobs import prepare,run,verify,partition
from aetheratlas.scene import Atlas
from aetheratlas.render import render_frame,path_backend


def test_partitions():
    for start in range(3):
        for n in range(1,21):
            for workers in range(1,5):
                ranges=partition(start,start+n,workers)
                assert [i for a,b in ranges for i in range(a,b)]==list(range(start,start+n))
    for value in (0,5,True,1.5):
        with pytest.raises(AtlasError):
            partition(0,4,value)


def test_snapshot_parallel_exact_resume_and_corruption(tmp_path):
    source=create_example(tmp_path/"source",seconds=1)
    one=tmp_path/"one"
    two=tmp_path/"two"
    a=prepare(source,one,start=0,end=4,profile="low")
    b=prepare(source,two,start=0,end=4,profile="low")
    digest=a["job_sha256"]
    assert digest==b["job_sha256"]
    assert (one/"job.json").read_bytes()==(two/"job.json").read_bytes()
    # Source edits cannot affect an already prepared snapshot.
    atlas=Atlas(source)
    (Path(source)/"project.json").write_text("invalid",encoding="utf-8")
    serial=run(one,digest,workers=1)
    parallel=run(two,digest,workers=2)
    assert parallel["workers"]==2
    assert serial["frame_set_sha256"]==parallel["frame_set_sha256"]
    assert parallel["frame_count"]==4
    with path_backend("reference"):
        for frame in range(4):
            expected=atlas.compile(frame,"low")
            path=two/"frames"/f"{frame:08d}.png"
            assert path.read_bytes()==render_frame(expected.display)
            assert path.with_suffix(".scene.json").read_bytes()==canonical(expected.metadata)
    reused=run(two,digest,workers=2)
    assert sum(x["reused"] for x in reused["ranges"])==4
    (two/"frames/00000001.png").write_bytes(b"corrupt")
    with pytest.raises(AtlasError,match="corrupt frame"):
        verify(two,digest)
    repaired=run(two,digest,workers=2)
    assert sum(x["rendered"] for x in repaired["ranges"])==1
    assert repaired["frame_set_sha256"]==serial["frame_set_sha256"]
    assert verify(two,digest)["frame_count"]==4
    with pytest.raises(AtlasError,match="manifest SHA"):
        verify(two,"0"*64)
    (two/"snapshot/project.json").write_bytes(b"{}")
    with pytest.raises((AtlasError,ValueError)):
        verify(two,digest)


def test_interrupted_worker_resume(tmp_path,monkeypatch):
    from aetheratlas import render_jobs
    source=create_example(tmp_path/"source",seconds=1)
    root=tmp_path/"job"
    digest=prepare(source,root,start=0,end=3,profile="low")["job_sha256"]
    original=render_jobs.render_one
    def failure(atlas,frame,profile):
        if frame==1:
            raise RuntimeError("injected worker failure")
        return original(atlas,frame,profile)
    monkeypatch.setattr(render_jobs,"render_one",failure)
    with pytest.raises(RuntimeError,match="injected"):
        run(root,digest)
    assert not (root/"result.json").exists()
    assert (root/"frames/00000000.record.json").is_file()
    assert not (root/"frames/00000001.record.json").exists()
    monkeypatch.setattr(render_jobs,"render_one",original)
    result=run(root,digest)
    assert result["ranges"][0]["reused"]==1
    assert result["ranges"][0]["rendered"]==2
    assert verify(root,digest)["frame_count"]==3
