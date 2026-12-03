"""Generate an example manifest; review source before approving its digest."""
import argparse
import hashlib
import json
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument("example",nargs="?",choices=["tsv_points","equirectangular","frame_label"],default="tsv_points")
args=parser.parse_args()
root=Path(__file__).resolve().parent
script=root/(args.example+".py")
capability={"tsv_points":"data-reader","equirectangular":"projection","frame_label":"render-component"}[args.example]
info={"api_version":1,"id":args.example.replace("_","-"),"version":"1.0.0","capability":capability,
      "enabled":True,"dependencies":{"python":">=3.11,<3.13","third_party":[]},
      "entry":script.name,"sha256":hashlib.sha256(script.read_bytes()).hexdigest()}
raw=(json.dumps(info,indent=2,sort_keys=True)+"\n").encode("utf-8")
(root/"manifest.json").write_bytes(raw)
print(hashlib.sha256(raw).hexdigest())
