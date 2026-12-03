import math
import pytest
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.history import state,camera_center,snapshot_transition
from aetheratlas.timeline import split_project,edit_project
from aetheratlas.project import AtlasError,Project
from fastapi.testclient import TestClient
from aetheratlas.studio import create_app

def test_split_preserves_all_integer_frames(tmp_path):
    root=create_example(tmp_path/"film",seconds=2)
    raw=Atlas(root).project.model_dump(mode="json")
    raw["scenes"][0]["map"]["projection"]="equal-earth"
    raw["scenes"][0]["tracks"] += [
       {"target":"camera.rotation","keys":[{"frame":0,"value":350.},{"frame":47,"value":10.,"easing":"cubic"}]},
       {"target":"camera.center_lon","keys":[{"frame":0,"value":13.},{"frame":47,"value":23.,"easing":"smoothstep"}]},
       {"target":"camera.center_lat","keys":[{"frame":0,"value":34.},{"frame":47,"value":42.,"easing":"smoothstep"}]}]
    original=Project.model_validate(raw)
    edited=split_project(original,"opening",21,"second")
    for f in range(48):
        before,year,a=state(original,f)
        after,year2,b=state(edited,f)
        assert year==year2
        for target in ("camera.zoom","journey.progress"):
            assert a[target]==pytest.approx(b[target],abs=1e-12)
        assert (a["camera.rotation"]-b["camera.rotation"]+180)%360-180==pytest.approx(0,abs=1e-10)
        assert math.dist(camera_center(before,f),camera_center(after,f))<.02
        assert [o.text for o in before.overlays if o.start_frame<=f<o.end_frame]==[o.text for o in after.overlays if o.start_frame<=f<o.end_frame]

def test_split_history_fade(tmp_path):
    p=Atlas(create_example(tmp_path/"hist","historical-snapshots",seconds=2)).project
    with pytest.raises(AtlasError,match="active historical"):
        split_project(p,"opening",17,"bad")
    q=split_project(p,"opening",12,"next")
    for f in range(p.settings.frames):
        a,y,_=state(p,f);b,z,_=state(q,f)
        assert y==z
        assert snapshot_transition(a,f)==snapshot_transition(b,f)

def test_atomic_pair_commands_and_raw_editor(tmp_path):
    root=create_example(tmp_path/"edit",seconds=1)
    app=create_app(root,test_host="testserver")
    with TestClient(app) as c:
        headers={"X-Atlas-Session":app.state.session}
        old=c.get("/api/project").json()
        def command(revision,action,**kw):
            return c.post("/api/timeline",headers=headers,json={"revision":revision,"command":{"scene":"opening","action":action,**kw}})
        a=command(old["revision"],"set",frame=4,target="camera.center_lon",value=20.,easing="smoothstep")
        assert a.status_code==200,a.text
        rev=a.json()["revision"]
        assert command(old["revision"],"set",frame=5,target="camera.center_lat",value=40.,easing="linear").status_code==409
        b=command(rev,"set",frame=10,target="camera.center_lat",value=41.,easing="cubic")
        assert b.status_code==200,b.text
        rev=b.json()["revision"]
        moved=command(rev,"move",frame=8,old=10,target="camera.center_lon")
        assert moved.status_code==200,moved.text
        ts=[t for t in moved.json()["project"]["scenes"][0]["tracks"] if t["target"].startswith("camera.center")]
        assert len(ts)==2 and all([k["frame"] for k in t["keys"]]==[4,8] for t in ts)
        deleted=command(moved.json()["revision"],"delete",frame=8,target="camera.center_lat")
        assert deleted.status_code==200,deleted.text
        assert c.post("/api/parse",headers=headers,json={"text":'{"x":1,"x":2}'}).status_code==422


def test_redundant_date_key_does_not_cancel_fade(tmp_path):
    p=Atlas(create_example(tmp_path/"repeat","historical-snapshots",seconds=3)).project
    raw=p.model_dump(mode="json")
    t=next(t for t in raw["scenes"][0]["tracks"] if t["target"]=="history.year")
    t["keys"].insert(2,{"frame":26,"value":1.,"easing":"step"})
    q=Project.model_validate(raw)
    assert snapshot_transition(q.scenes[0],26)==snapshot_transition(p.scenes[0],26)
