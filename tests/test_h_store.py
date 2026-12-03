from io import BytesIO
import json
import zipfile
import pytest
from PIL import Image
from aetheratlas.history_store import LabStore,export_pack,replay_pack,migrate_project
from aetheratlas.evidence import EvidenceGraph
from aetheratlas.project import AtlasError,canonical,file_sha
from aetheratlas.workspace import RevisionConflict
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.history import active

def setup(tmp_path):
    root=tmp_path/"workspace";root.mkdir()
    store=LabStore(root)
    lab,rev=store.init({"sources":[{"id":"s","title":"Fixture","rights":"Original synthetic image","locator":"test fixture"}]})
    buf=BytesIO();Image.new("RGB",(100,80),"white").save(buf,format="PNG")
    lab,rev=store.import_scan(buf.getvalue(),id="scan",title="Fixture",source_id="s",rights_attestation="Original fixture",
        rights_confirmed=True,expected=rev)
    return store,lab,rev,buf.getvalue()

def test_revision_scan_original_and_pack_replay(tmp_path):
    store,lab,rev,raw=setup(tmp_path)
    assert (store.root/lab.scans[0].path).read_bytes()==raw
    with pytest.raises(RevisionConflict):
        store.save(lab,"stale")
    doc=lab.model_dump(mode="json");doc["title"]="Changed"
    _,new=store.save(doc,rev)
    assert new!=rev
    with pytest.raises(RevisionConflict):
        store.save(doc,rev)
    p=tmp_path/"history.zip";q=tmp_path/"repeat.zip"
    export_pack(store.workspace,p);export_pack(store.workspace,q)
    assert file_sha(p)==file_sha(q)
    fresh=tmp_path/"fresh";fresh.mkdir()
    replay_pack(p,fresh)
    got,_=LabStore(fresh).snapshot()
    assert canonical(got)==canonical(store.snapshot()[0])
    assert (fresh/"history-lab"/got.scans[0].path).read_bytes()==raw
    with pytest.raises(AtlasError,match="overwrite"):
        replay_pack(p,fresh)
    scan=store.root/lab.scans[0].path
    scan.write_bytes(raw+b" ")
    with pytest.raises(AtlasError,match="hash"):
        store.snapshot()

def test_pack_tamper_and_traversal(tmp_path):
    store,lab,rev,_=setup(tmp_path)
    p=tmp_path/"history.zip";export_pack(store.workspace,p)
    with zipfile.ZipFile(p) as original:
        files={i.filename:original.read(i) for i in original.infolist()}
    for mode in ("hash","path","duplicate"):
        fresh=tmp_path/mode;fresh.mkdir()
        bad=tmp_path/(mode+".zip")
        altered=dict(files)
        if mode=="hash":
            altered["lab.json"]+=b" "
        if mode=="path":
            altered["../escape"]=b"bad"
            m=json.loads(altered["manifest.json"])
            m["files"]["../escape"]={"bytes":3,"sha256":"0"*64}
            altered["manifest.json"]=canonical(m)
        with zipfile.ZipFile(bad,"w") as z:
            for k,v in altered.items():
                z.writestr(k,v)
            if mode=="duplicate":
                z.writestr("lab.json",altered["lab.json"])
        with pytest.raises(AtlasError):
            replay_pack(bad,fresh)
        assert not (fresh/"history-lab").exists() and not (tmp_path/"escape").exists()

def test_migration_preserves_exact_old_year_semantics(tmp_path):
    root=create_example(tmp_path/"old","historical-snapshots",seconds=3)
    before=file_sha(root/"project.json")
    atlas=Atlas(root)
    lab,_=migrate_project(root)
    assert file_sha(root/"project.json")==before
    graph=EvidenceGraph(lab)
    for year in range(-12,13):
        old={v.version_id for scene in atlas.project.scenes for layer in scene.layers for v in active(layer.versions,year)}
        result=graph.query({"date":{"earliest":{"year":year,"original":str(year)}}})
        new={c["assertion"]["literal"] for v in result["views"] for c in v["claims"] if c["date_match"]=="definite"}
        assert new==old

def test_resolution_append_only(tmp_path):
    root=tmp_path/"w";root.mkdir();store=LabStore(root)
    lab,rev=store.init({"sources":[{"id":"s","title":"test","rights":"fixture","locator":"test"}],"places":[{"id":"athens","label":"Athens","source_ids":["s"],"aliases":[{"id":"el","name":"Αθήνα","source_ids":["s"]}]}]})
    q={"name":"Αθηνα"}
    result=EvidenceGraph(lab).gazetteer.search(q)
    lab,rev=store.confirm(q,"athens","el",result["candidate_sha256"],"Confirmed manually","r",rev)
    assert len(lab.resolutions)==1
    doc=lab.model_dump(mode="json");doc["resolutions"]=[]
    with pytest.raises(AtlasError,match="append-only"):
        store.save(doc,rev)


def test_confirmation_snapshot_hash_detects_changed_candidate(tmp_path):
    root=tmp_path/"w";root.mkdir();store=LabStore(root)
    lab,rev=store.init({"sources":[{"id":"s","title":"Fixture","rights":"Original","locator":"fixture"}],"places":[{"id":"a","label":"A","source_ids":["s"],"aliases":[{"id":"en","name":"A","source_ids":["s"]}]}]})
    q={"name":"A"}
    row=EvidenceGraph(lab).gazetteer.search(q)
    lab,rev=store.confirm(q,"a","en",row["candidate_sha256"],"Selected explicitly","r",rev)
    doc=lab.model_dump(mode="json")
    doc["resolutions"][0]["candidate_snapshot"][0]["name"]="Tampered"
    from aetheratlas.evidence import Lab
    with pytest.raises(ValueError,match="snapshot hash"):
        Lab.model_validate(doc)


def test_digitized_region_export_and_original_scan_replay(tmp_path):
    from aetheratlas.history_views import export_views
    from aetheratlas.chronology import legacy_occurrence
    from aetheratlas.geo import geometry
    store,lab,rev,raw=setup(tmp_path)
    doc=lab.model_dump(mode="json")
    doc["scans"][0]["controls"]=[
        {"id":f"p{i}","pixel":[x,y],"lonlat":[22+.01*x,38-.01*y],
         "holdout":i==4,"source_ids":["s"]}
        for i,(x,y) in enumerate([(0.,0.),(100.,0.),(100.,80.),(0.,80.),(40.,30.)])]
    lab,rev=store.save(doc,rev)
    lab,rev=store.digitize({"id":"region","title":"Synthetic test region","scan_id":"scan",
        "rings":[[[10.,10.],[80.,10.],[80.,60.],[10.,60.],[10.,10.]],
                 [[20.,20.],[30.,20.],[30.,30.],[20.,30.],[20.,20.]]]},0.,rev)
    doc=lab.model_dump(mode="json")
    t=legacy_occurrence(1896).model_dump(mode="json")
    doc["nodes"]=[{"id":"n","kind":"region-version","title":"Synthetic test region","digitized_id":"region","status":"approximate","source_ids":["s"],"temporal":t}]
    doc["views"]=[{"id":"v","title":"Synthetic fixture"}]
    doc["assertions"]=[{"id":"a","view_id":"v","subject":"n","relation":"digitized-outline","literal":"Approximate test outline","source_ids":["s"],"status":"approximate","temporal":t}]
    lab,rev=store.save(doc,rev)
    query={"date":{"earliest":{"year":1896,"original":"1896"}},"bounds":[21.,36.,25.,40.]}
    out=tmp_path/"view";manifest=export_views(store.workspace,out,query)
    project=json.loads((out/"view-01/project.json").read_text(encoding="utf-8"))
    layer=next(l for l in project["scenes"][0]["layers"] if l["id"].startswith("region-"))
    assert layer["status"]=="approximate" and layer["source_ids"]==["s"]
    dataset=next(d for d in project["datasets"] if d["id"]==layer["dataset"])
    shape=geometry(json.loads((out/"view-01"/dataset["path"]).read_text(encoding="utf-8"))["features"][0]["geometry"])
    assert shape.is_valid and len(shape.interiors)==1 and shape.area==pytest.approx(.34,abs=1e-10)
    assert (out/"comparison.png").is_file()
    pack=tmp_path/"scan-pack.zip";export_pack(store.workspace,pack)
    fresh=tmp_path/"fresh";fresh.mkdir();replay_pack(pack,fresh)
    assert (fresh/"history-lab"/lab.scans[0].path).read_bytes()==raw
    assert export_views(fresh,tmp_path/"replay-view",query)==manifest
