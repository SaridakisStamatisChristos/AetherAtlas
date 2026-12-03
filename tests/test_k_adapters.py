from pathlib import Path
import sys,json
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"adapters"/"src"))
from atlas_exchange.adapt import adapt
from atlas_exchange import load,ExchangeError
from aetheratlas.demo import create_example
from aetheratlas.exchange import plate
from aetheratlas.project import file_sha

def test_pinned_adapter_documents(tmp_path):
    root=create_example(tmp_path/"map",seconds=1)
    p=tmp_path/"plate";m=plate(root,p,profile="draft",hold_frames=72)
    for name in ("aetherpaper","aethermotion","docuframe","aetherscholar","hyperframes","aetherrendering","aethercartoon"):
        out=tmp_path/name
        r=adapt(p,name,out)
        assert r["source_ids"]==m["source_ids"]
        assert load(out/"atlas").manifest==m
        assert file_sha(out/"atlas/exchange.json")==file_sha(p/"exchange.json")
        for path,digest in r["files"].items():assert file_sha(out/path)==digest
    motion=json.loads((tmp_path/"aethermotion/media-import.json").read_text(encoding="utf-8"))
    assert len(motion["licence"].encode("utf-16-le"))//2<=80
    assert len(motion["source"].encode("utf-16-le"))//2<=300
    assert len(motion["attribution"].encode("utf-16-le"))//2<=200
    assert "public domain" in motion["licence"]
    paper=json.loads((tmp_path/"aetherpaper/project.json").read_text(encoding="utf-8"))
    assert paper["scenes"][0]["duration"]==3 and paper["canvas"]["fps"]==24
    doc=json.loads((tmp_path/"docuframe/film.json").read_text(encoding="utf-8"))
    assert doc["beats"][0]["source"].startswith("Sources:") and doc["beats"][0]["t"]==0
    assert "Native" not in (tmp_path/"aetherrendering/ATTRIBUTION.md").read_text(encoding="utf-8")
    scholar=(tmp_path/"aetherscholar/figure.md").read_text(encoding="utf-8")
    assert "Source bibliography" in scholar and m["producer_sha256"] in scholar
    with pytest.raises(ExchangeError):adapt(p,"docuframe",tmp_path/"docuframe")
    alpha=tmp_path/"alpha";plate(root,alpha,profile="draft",hold_frames=72,transparent=True)
    with pytest.raises(ExchangeError,match="JPEG"):adapt(alpha,"docuframe",tmp_path/"bad")
