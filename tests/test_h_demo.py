from aetheratlas.history_demo import create_history_demo,demo_query
from aetheratlas.history_views import export_views
from aetheratlas.history_store import LabStore,export_pack,replay_pack
from aetheratlas.evidence import EvidenceGraph
from aetheratlas.project import canonical,file_sha
from PIL import Image

def test_period_demo_conflicting_source_counts_and_replay(tmp_path):
    root=tmp_path/"athens"
    lab,_=create_history_demo(root)
    graph=EvidenceGraph(lab);query=demo_query()
    result=graph.query(query)
    rows=[c for v in result["views"] for c in v["claims"]]
    claims={r["assertion"]["id"]:r for r in rows}
    assert claims["ioc-date"]["date_match"]==claims["oly-date"]["date_match"]=="definite"
    assert claims["ioc-count"]["assertion"]["literal"]=="241 entrants / 14 nations"
    assert claims["oly-count"]["assertion"]["literal"]=="176 participants / 13 countries"
    assert set(result["dispute_groups"]["participation"])=={"ioc-count","oly-count"}
    assert any(i["id"]=="venue-footprint" and i["kind"]=="missing-region-geometry" for i in graph.audit()["issues"])
    before=file_sha(root/"project.json")
    out=tmp_path/"comparison"
    manifest=export_views(root,out,query)
    assert manifest["views"]==["ioc","olympedia"]
    assert file_sha(root/"project.json")==before
    assert (out/"comparison.png").is_file() and (out/"comparison.svg").is_file()
    assert Image.open(out/"comparison.png").width==1600
    for name,r in manifest["files"].items():
        assert file_sha(out/name)==r["sha256"]
    assert b"olympedia-1896" in (out/"evidence.json").read_bytes()
    assert "historical boundaries" in (out/"bibliography.md").read_text(encoding="utf-8") or "historical" in lab.coverage_note
    pack=tmp_path/"athens.zip";export_pack(root,pack)
    fresh=tmp_path/"fresh";fresh.mkdir();replay_pack(pack,fresh)
    assert canonical(LabStore(fresh).snapshot()[0])==canonical(lab)
    other=export_views(fresh,tmp_path/"replay-view",query)
    assert manifest==other
