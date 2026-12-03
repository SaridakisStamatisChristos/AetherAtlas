import pytest
from aetheratlas.evidence import Lab,EvidenceGraph
from aetheratlas.chronology import legacy_occurrence
from aetheratlas.project import canonical

def fixture():
    t=legacy_occurrence(1896).model_dump(mode="json")
    return {"sources":[{"id":"s1","title":"Account one","rights":"citation","locator":"fixture one"},{"id":"s2","title":"Account two","rights":"citation","locator":"fixture two"}],
        "places":[{"id":"city","label":"City","coordinates":[23.7,38.],"source_ids":["s1"],
                   "aliases":[{"id":"name","name":"City","source_ids":["s1"]}]}],
        "nodes":[{"id":"event","kind":"event","title":"Fixture event","place_ids":["city"],"source_ids":["s1"],"temporal":t,"status":"documented"},
                 {"id":"group","kind":"group","title":"Unknown group"}],
        "views":[{"id":"a","title":"Account A"},{"id":"b","title":"Account B"}],
        "assertions":[{"id":"a1","view_id":"a","subject":"event","relation":"reported-count","literal":"14","source_ids":["s1"],"temporal":t,"status":"disputed","dispute_group":"count"},
                      {"id":"b1","view_id":"b","subject":"event","relation":"reported-count","literal":"13","source_ids":["s2"],"temporal":t,"status":"disputed","dispute_group":"count"},
                      {"id":"draft","view_id":"b","subject":"group","relation":"possible-link","object_id":"event"}]}

def test_conflicting_sources_and_date_region_queries():
    lab=Lab.model_validate(fixture());g=EvidenceGraph(lab)
    q={"date":{"earliest":{"year":1896,"original":"1896"}},"bounds":[20.,35.,25.,40.]}
    rows=g.query(q)
    assert rows["claim_count"]==3
    assert rows["dispute_groups"]=={"count":["a1","b1"]}
    a,b=rows["views"]
    assert a["claims"][0]["assertion"]["literal"]=="14"
    assert b["claims"][0]["assertion"]["literal"]=="13"
    assert b["claims"][0]["assertion_source_ids"]==["s2"]
    assert {s["id"] for s in b["claims"][0]["sources"]}=={"s1","s2"}
    assert g.query({**q,"view_ids":["a"]})["claim_count"]==1
    assert g.query(q)["claim_count"]==3
    assert canonical(lab)==canonical(Lab.model_validate(fixture()))
    assert g.query({"date":{"earliest":{"year":1900,"original":"1900"}}})["claim_count"]==1
    assert any(i["kind"]=="missing-assertion-evidence" for i in g.audit()["issues"])

@pytest.mark.parametrize("target",["object_id","subject","view_id"])
def test_missing_graph_refs_rejected(target):
    doc=fixture()
    if target=="object_id":
        doc["assertions"][0].pop("literal")
    doc["assertions"][0][target]="not-existing"
    with pytest.raises(ValueError):
        Lab.model_validate(doc)

def test_unknown_evidence_not_auto_promoted():
    doc=fixture()
    doc["assertions"][-1]["status"]="documented"
    with pytest.raises(ValueError):
        Lab.model_validate(doc)
