import csv,json
from io import StringIO
import pytest
from PIL import Image
from aetheratlas.analysis_demo import demo
from aetheratlas.quantitative import report,AnalysisStore
from aetheratlas.analysis_view import export
from aetheratlas.project import file_sha,canonical
from aetheratlas.workspace import RevisionConflict

def test_linked_fixed_range_and_export(tmp_path):
    doc=demo()
    q={"time":2005,"compare_time":2010,"regions":["west","east"],"selected":"west"}
    r=report(doc,q)
    assert r["rows"][0]["value"] is None and r["rows"][0]["missing_reason"]=="missing numerator"
    assert r["rows"][1]["value"]==16
    assert r["series"][1]==r["rows"][1]
    assert r["comparison"][1]["value"]==pytest.approx(25/1300*1000)
    assert r["axis_range"]==report(doc,{"time":2000})["axis_range"]
    assert r["thematic"]["bins"]==report(doc,{"time":2010})["thematic"]["bins"]
    assert r["flow"]["time"]==2005
    manifest=export(doc,q,tmp_path/"view")
    assert Image.open(tmp_path/"view/figure.png").size==(1600,1210)
    for name,rec in manifest["files"].items():assert file_sha(tmp_path/"view"/name)==rec["sha256"]
    rows=list(csv.DictReader(StringIO((tmp_path/"view/current.csv").read_text(encoding="utf-8"))))
    assert rows[0]["value"]=="" and float(rows[1]["value"])==r["rows"][1]["value"]
    raw=(tmp_path/"view/report.json").read_bytes()
    assert raw==canonical(r)
    assert json.loads(raw.decode("utf-8"))==r
    assert json.loads(raw.decode("utf-8"))["density"]["unit"]=="fictional mass / km²"
    assert export(doc,q,tmp_path/"repeat")==manifest
def test_store_revision(tmp_path):
    store=AnalysisStore(tmp_path)
    doc,rev=store.save(demo())
    assert canonical(store.snapshot()[0])==canonical(doc)
    with pytest.raises(RevisionConflict): store.save(doc)
    with pytest.raises(RevisionConflict): store.save(doc,"bad")
    doc.title="Changed";_,new=store.save(doc,rev)
    assert rev!=new


def test_export_preserves_multilingual_metadata_under_legacy_encoding(tmp_path):
    doc=demo()
    doc.title="Αθήνα / 海 / São Paulo"
    doc.thematic.unit="περιπτώσεις / 1,000 κάτοικοι"
    doc.sources[0].title="Πηγή / Source"
    q={"time":2005,"selected":"west"}
    expected=report(doc,q)
    export(doc,q,tmp_path/"unicode")
    raw=(tmp_path/"unicode/report.json").read_bytes()
    assert raw==canonical(expected)
    assert json.loads(raw)["title"]==doc.title
    assert json.loads(raw)["thematic"]["unit"]==doc.thematic.unit
    assert json.loads(raw)["sources"][0]["title"]==doc.sources[0].title
    # Reproduce the original failure without depending on the host locale.
    legacy=json.loads(raw.decode("cp1252",errors="replace"))
    assert legacy["title"]!=doc.title
    assert legacy["density"]["unit"]!=expected["density"]["unit"]
