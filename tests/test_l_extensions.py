import json
from pathlib import Path
import shutil

import pytest

from aetheratlas.extensions import convert,load_manifest
from aetheratlas.project import AtlasError,canonical,sha
from aetheratlas.demo import create_example
from aetheratlas.cli import main
from aetheratlas.scene import Atlas


def package(tmp_path,code=None,**changes):
    root=tmp_path/"extensions"
    root.mkdir(exist_ok=True)
    script=root/"reader.py"
    if code is None:
        shutil.copyfile(Path("examples/extensions/tsv_points.py"),script)
    else:
        script.write_text(code,encoding="utf-8")
    info={"api_version":1,"id":"tsv-points","version":"1.0.0","capability":"data-reader",
          "enabled":True,"dependencies":{"python":">=3.11,<3.13","third_party":[]},
          "entry":"reader.py","sha256":sha(script.read_bytes()),**changes}
    raw=canonical(info)
    manifest=root/"manifest.json"
    manifest.write_bytes(raw)
    return manifest,sha(raw)


def test_real_cli_import_and_disable_recover(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    manifest,digest=package(tmp_path)
    source=Path("examples/extensions/points.tsv")
    result,proof=convert(manifest,digest,source.read_bytes())
    assert len(json.loads(result)["features"])==2
    assert proof["output_sha256"]==sha(result)
    args=["extension","import",str(manifest),str(root),str(source),"--approved-sha256",digest,
          "--id","ext-points","--source","illustration"]
    assert main(args)==0
    assert set(Atlas(root).data["ext-points"])=={"athens","chania"}
    original=(root/"project.json").read_bytes()
    disabled,disabled_hash=package(tmp_path,enabled=False)
    args[6]=disabled_hash
    assert main(args)==2
    assert (root/"project.json").read_bytes()==original
    recovered,restored_hash=package(tmp_path)
    assert recovered==manifest and restored_hash==digest
    assert load_manifest(recovered,restored_hash)[0]["enabled"]


@pytest.mark.parametrize("changes,match",[
    ({"api_version":2},"API version"),({"capability":"projection"},"capability"),
    ({"enabled":False},"disabled"),({"version":"latest"},"version"),
    ({"entry":"../reader.py"},"filename"),({"dependencies":{}},"dependencies"),
    ({"sha256":"0"*64},"script SHA-256")])
def test_manifest_contract(tmp_path,changes,match):
    manifest,digest=package(tmp_path,**changes)
    with pytest.raises(AtlasError,match=match):
        load_manifest(manifest,digest)


def test_operator_approval_and_tamper(tmp_path):
    manifest,digest=package(tmp_path)
    with pytest.raises(AtlasError,match="operator-approved"):
        load_manifest(manifest,"0"*64)
    (manifest.parent/"reader.py").write_text("print('tampered')",encoding="utf-8")
    with pytest.raises(AtlasError,match="script SHA-256"):
        load_manifest(manifest,digest)


@pytest.mark.parametrize("code,match",[
    ("print('not json')","invalid extension JSON"),
    ("print('{}')","FeatureCollection"),
    ("raise SystemExit(7)","exit code 7"),
    ("import time; time.sleep(5)","timed out"),
    ("print('x' * (11*1024*1024))","output exceeds")])
def test_fault_containment(tmp_path,code,match):
    manifest,digest=package(tmp_path,code)
    with pytest.raises(AtlasError,match=match):
        convert(manifest,digest,b"",timeout=.2 if "sleep" in code else 10)
