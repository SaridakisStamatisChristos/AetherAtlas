"""Emit generated schema bytes, not a manually reconstructed schema."""
from pathlib import Path
import base64,json
for p in sorted(Path("schemas").glob("history-*-v1.json")):
    raw=base64.b64encode(p.read_bytes()).decode("ascii")
    for i in range(0,len(raw),4096):
        print("ATLAS_H_SCHEMA "+json.dumps({"path":str(p).replace("\\","/"),"index":i//4096,"base64":raw[i:i+4096]},separators=(",",":")))
