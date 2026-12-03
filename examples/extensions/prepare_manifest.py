"""Generate the example manifest; review source before approving its digest."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
script=root/"tsv_points.py"
info={"api_version":1,"id":"tsv-points","version":"1.0.0","capability":"data-reader",
      "enabled":True,"dependencies":{"python":">=3.11,<3.13","third_party":[]},
      "entry":script.name,"sha256":hashlib.sha256(script.read_bytes()).hexdigest()}
raw=(json.dumps(info,indent=2,sort_keys=True)+"\n").encode("utf-8")
(root/"manifest.json").write_bytes(raw)
print(hashlib.sha256(raw).hexdigest())
