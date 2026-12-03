from concurrent.futures import ThreadPoolExecutor
import json
import pytest

from aetheratlas.demo import create_example
from aetheratlas.preview_cache import PreviewCache
from aetheratlas.project import AtlasError,canonical
from aetheratlas.render import render_frame
from aetheratlas.scene import Atlas
from aetheratlas.workspace import Workspace
from aetheratlas.studio import create_app
from fastapi.testclient import TestClient


def test_cache_exact_equivalence_and_eviction(tmp_path):
    a=Atlas(create_example(tmp_path/"map",seconds=1))
    c=PreviewCache(max_entries=2)
    for frame in (0,1,2):
        expected=a.compile(frame,"draft")
        entry=c.get(a,frame)
        assert entry.png==render_frame(expected.display)
        assert entry.metadata==canonical(expected.metadata)
        assert c.inspect(a,frame)==entry.metadata
        assert c.get(a,frame) is entry
    assert c.stats()["entries"]==2
    assert c.stats()["evictions"]==1
    assert c.stats()["hits"]==6
    assert c.stats()["misses"]==3
    c.get(a,0)
    assert c.stats()["evictions"]==2
    with pytest.raises(AtlasError):
        c.get(a,-1)
    c.clear()
    assert c.stats()["bytes"]==0 and c.stats()["entries"]==0


def test_content_invalidation_and_budget(tmp_path,monkeypatch):
    w=Workspace(create_example(tmp_path/"map",seconds=1))
    a,rev=w.snapshot()
    c=PreviewCache()
    original=c.get(a,0)
    doc=a.project.model_dump(mode="json")
    doc["title"]="Changed source and viewport"
    doc["sources"][0]["title"]="Corrected source title"
    doc["settings"]["width"]=800
    doc["settings"]["height"]=600
    b,_=w.save(doc,rev)
    changed=c.get(b,0)
    assert original.metadata!=changed.metadata
    assert original.png!=changed.png
    assert c.get(b,0) is changed
    assert c.stats()["misses"]==2
    assert json.loads(changed.metadata)["project_sha256"]==b.project_hash
    tiny=PreviewCache(max_bytes=1)
    assert tiny.get(a,0).png==original.png
    assert tiny.stats()["entries"]==0 and tiny.stats()["bytes"]==0
    import aetheratlas.preview_cache as module
    monkeypatch.setattr(module,"check_assets",lambda:{"changed-font":"bad"})
    with pytest.raises(AtlasError,match="assets changed"):
        c.get(b,0)


def test_same_frame_single_flight_and_api(tmp_path):
    root=create_example(tmp_path/"map",seconds=1)
    a=Atlas(root)
    c=PreviewCache()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(lambda _:c.get(a,3),range(4)))
    assert all(v is results[0] for v in results)
    assert c.stats()["misses"]==1 and c.stats()["hits"]==3
    app=create_app(root,test_host="testserver")
    with TestClient(app) as client:
        rev=client.get("/api/project").json()["revision"]
        params={"revision":rev,"frame":3}
        png=client.get("/api/preview",params=params)
        assert png.status_code==200 and png.content==results[0].png
        info=client.get("/api/inspect",params=params)
        assert info.status_code==200 and info.json()==json.loads(results[0].metadata)
        assert app.state.previews.stats()["misses"]==1
        assert app.state.previews.stats()["hits"]==1
    assert app.state.previews.stats()["entries"]==0


def test_date_and_dataset_content_invalidation(tmp_path):
    from aetheratlas.project import sha
    w=Workspace(create_example(tmp_path/"map",seconds=1))
    a,rev=w.snapshot()
    c=PreviewCache()
    original=c.get(a,0)
    doc=a.project.model_dump(mode="json")
    doc["scenes"][0]["year"]=2024
    b,rev=w.save(doc,rev)
    changed=c.get(b,0)
    assert changed.metadata!=original.metadata
    assert json.loads(changed.metadata)["year_label"]!=json.loads(original.metadata)["year_label"]
    fixture={"type":"FeatureCollection","features":[{"type":"Feature","id":"p",
             "properties":{"name":"Test"},"geometry":{"type":"Point","coordinates":[20,39]}}]}
    d,rev=w.import_geojson(canonical(fixture),"test-points","illustration","illustrative",rev)
    doc=d.project.model_dump(mode="json")
    doc["scenes"][0]["layers"].append({"id":"test-points","type":"geometry",
        "dataset":"test-points","role":"illustrative","source_ids":["illustration"]})
    d,rev=w.save(doc,rev)
    first=c.get(d,0)
    fixture["features"][0]["geometry"]["coordinates"]=[24,39]
    raw=canonical(fixture)
    doc=d.project.model_dump(mode="json")
    data=next(x for x in doc["datasets"] if x["id"]=="test-points")
    data["path"]="datasets/"+sha(raw)+".geojson"
    data["sha256"]=sha(raw)
    (w.root/data["path"]).write_bytes(raw)
    e,_=w.save(doc,rev)
    second=c.get(e,0)
    assert c.key(d,0,"draft")!=c.key(e,0,"draft")
    assert second.metadata!=first.metadata
    assert second.png==render_frame(e.compile(0,"draft").display)
    assert second.metadata==canonical(e.compile(0,"draft").metadata)


def test_api_rejects_tamper_even_with_unchanged_stamp(tmp_path,monkeypatch):
    root=create_example(tmp_path/"map",seconds=1)
    app=create_app(root,test_host="testserver")
    store=app.state.workspace
    with TestClient(app) as client:
        rev=client.get("/api/project").json()["revision"]
        params={"revision":rev,"frame":0}
        original=client.get("/api/preview",params=params)
        assert original.status_code==200
        path=root/store.atlas.project.datasets[0].path
        data=path.read_bytes()
        stamp=store.data_stamp
        monkeypatch.setattr(store,"stamp",lambda atlas:stamp)
        # Reproduce metadata collision independently of host stat semantics.
        path.write_bytes(bytes([data[0]^1])+data[1:])
        assert client.get("/api/preview",params=params).status_code==422
        assert client.get("/api/inspect",params=params).status_code==422
        path.write_bytes(data)
        restored=client.get("/api/preview",params=params)
        assert restored.status_code==200 and restored.content==original.content
