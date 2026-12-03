import pytest
from aetheratlas.demo import create_example
from aetheratlas.workspace import Workspace
from aetheratlas.project import AtlasError

def test_external_dataset_tampering_invalidates_live_snapshot(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    w=Workspace(root)
    p=root/"datasets"/"land.geojson"
    p.write_bytes(p.read_bytes()+b" ")
    with pytest.raises(AtlasError,match="checksum mismatch"):
        w.snapshot()
