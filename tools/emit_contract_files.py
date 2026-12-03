"""Print deterministic generated schema/example text for connector-only repository transfer."""
from pathlib import Path
import tempfile
import json
from aetheratlas.demo import EXAMPLES,create_example
from aetheratlas.project import Project,Dataset,canonical
from aetheratlas.segment import Segment

def emit(path,data):
    print("ATLAS_FILE "+json.dumps({"path":path,"content":data},ensure_ascii=True,separators=(",",":")))

for name,model in [("project",Project),("dataset",Dataset),("segment",Segment)]:
    emit("schemas/"+name+"-v1.json",canonical(model.model_json_schema()).decode("utf-8"))
with tempfile.TemporaryDirectory() as temp:
    for name in EXAMPLES:
        root=create_example(Path(temp)/name,name)
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.name!="land.geojson":
                emit("examples/"+name+"/"+path.relative_to(root).as_posix(),path.read_text(encoding="utf-8"))
