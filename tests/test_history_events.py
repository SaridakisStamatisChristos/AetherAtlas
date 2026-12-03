from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.history import snapshot_transition
from aetheratlas.project import Project,read_json
import pytest


def test_factual_event_demo(tmp_path):
    a=Atlas(create_example(tmp_path/"events","archival-dossier",seconds=3))
    assert a.compile(0,"draft").metadata["active_events"][0]["year"]==1894
    s=a.compile(24,"draft")
    assert s.metadata["active_events"][0]["year"]==1896
    assert "ioc-history" in s.metadata["source_ids"]
    assert s.metadata["active_events"][0]["status"]=="documented"
    assert a.compile(48,"draft").metadata["active_events"][0]["year"]==2004


def test_transition_exact_state_and_unpickable_ghost(tmp_path):
    a=Atlas(create_example(tmp_path/"history","historical-snapshots",seconds=3))
    p=a.project
    scene=p.scenes[0]
    start=p.settings.frames//3
    before=a.compile(start-1,"draft")
    assert before.metadata["selected_versions"][0]["version_id"]=="early"
    during=a.compile(start,"draft")
    assert during.metadata["year"]==1
    assert during.metadata["selected_versions"]==[]
    assert during.metadata["transition_artwork"]["from_year"]==-1
    assert all(x.feature!="early" for x in during.picks)
    assert a.compile(start+scene.snapshot_fade_frames,"draft").metadata["transition_artwork"] is None
    assert a.compile(2*start+1,"draft").metadata["selected_versions"][0]["version_id"]=="late"


def test_invalid_event_source(tmp_path):
    root=create_example(tmp_path/"events","archival-dossier",seconds=3)
    p=read_json(root/"project.json")
    p["scenes"][0]["events"][0]["source_ids"]=["missing"]
    with pytest.raises(ValueError,match="unknown source"):
        Project.model_validate(p)
