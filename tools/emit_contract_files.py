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

import base64
import io
import subprocess
import sys
from PIL import Image
for name in ("contact-sheet","mediterranean-passages","trade-network","archival-dossier"):
    p=Path("verification-output")/(name+".png")
    with Image.open(p) as im:
        im=im.convert("RGB")
        im.thumbnail((1200,900))
        stream=io.BytesIO()
        im.save(stream,format="JPEG",quality=86,optimize=True)
    data=base64.b64encode(stream.getvalue()).decode("ascii")
    for i in range(0,len(data),8192):
        print("ATLAS_BLOB "+json.dumps({"path":"docs/gallery/"+name+".jpg","index":i//8192,"base64":data[i:i+8192]},separators=(",",":")))
lock=subprocess.check_output([sys.executable,"-m","pip","freeze","--exclude-editable"],text=True)
emit("requirements-lock-ubuntu.txt",lock)
