import json
from pathlib import Path
import shutil
import wave

import pytest

from aetheratlas.demo import create_example
from aetheratlas.project import AtlasError,read_json
from aetheratlas.workspace import Workspace,RevisionConflict,package_workspace
from aetheratlas.video import checked_video,render_video,Cancellation,Cancelled,captions


def test_revisions_and_package(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    w=Workspace(root)
    a,old=w.snapshot()
    doc=a.project.model_dump(mode="json")
    doc["title"]="Αθήνα / revision"
    a,new=w.save(doc,old)
    assert old!=new and read_json(root/"project.last-good.json")["title"]!="Αθήνα / revision"
    with pytest.raises(RevisionConflict):
        w.save(doc,old)
    path=package_workspace(root,tmp_path/"p.zip")
    import zipfile
    with zipfile.ZipFile(path) as z:
        assert set(z.namelist())=={"README.md","datasets/land.geojson","project.json"}


def test_data_hash_tamper(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    (root/"datasets/land.geojson").write_text("{}")
    with pytest.raises(AtlasError):
        Workspace(root)


def test_actual_video(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    w=Workspace(root)
    a,rev=w.snapshot()
    doc=a.project.model_dump(mode="json")
    doc["settings"].update(width=640,height=360,frames=8)
    doc["scenes"][0]["end_frame"]=8
    for t in doc["scenes"][0]["tracks"]:
        t["keys"][-1]["frame"]=7
    doc["scenes"][0]["overlays"][0]["end_frame"]=8
    a,rev=w.save(doc,rev)
    out,manifest=render_video(a,"native")
    checked_video(out,640,360,24,8)
    assert manifest["frames"]==8 and manifest["alpha"] is False
    same,rec=render_video(a,"native",resume=True)
    assert same==out and rec["mp4_sha256"]==manifest["mp4_sha256"]
    assert out.with_suffix(".srt").read_text().startswith("1\n00:00:00,000 --> 00:00:00,333")
    with pytest.raises(AtlasError):
        render_video(a,"native")
    cancel=Cancellation()
    cancel.cancel()
    with pytest.raises(Cancelled):
        render_video(a,"native",overwrite=True,cancel=cancel)
    assert out.exists()
