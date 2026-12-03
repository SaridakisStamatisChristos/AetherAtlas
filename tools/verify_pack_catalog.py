"""Explicit CI acquisition only; production pack commands never download."""
from pathlib import Path
import urllib.request
import json
import sys
from aetheratlas.packs import CATALOG,COMMIT,prepare,verify,install
from aetheratlas.demo import create_example
from aetheratlas.render import render_frame
from aetheratlas.project import canonical

out=Path("verification-g-catalog")
out.mkdir(exist_ok=True)
src=out/"input";src.mkdir(exist_ok=True)
report=[]
# Download each exact pinned path, then prepare independently. Never accept a
# failed entry silently; preserve diagnostics for every entry.
for name in sorted(CATALOG):
    url=f"https://raw.githubusercontent.com/nvkelso/natural-earth-vector/{COMMIT}/geojson/{name}.geojson"
    try:
        path=src/(name+".geojson")
        with urllib.request.urlopen(url,timeout=60) as response,path.open("wb") as target:
            count=0
            while chunk:=response.read(1024*1024):
                count+=len(chunk)
                if count>256*1024*1024:
                    raise ValueError("catalog input byte cap exceeded")
                target.write(chunk)
        pack=out/"packs"/name
        m=prepare(src,pack,[name])
        verify(pack)
        report.append({"id":name,"state":"VERIFIED","record":m["records"][0]})
    except Exception as exc:
        report.append({"id":name,"state":"FAILED","error":str(exc)})
    print(json.dumps(report[-1]),flush=True)
(out/"catalog-evidence.json").write_bytes(canonical(report))
if any(v["state"]!="VERIFIED" for v in report):
    raise SystemExit(1)
# Actual offline rerender of both resolutions from locked local packs, no
# Python DNS/socket access permitted after acquisition.
def deny(event,args):
    if event in ("socket.connect","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr"):
        raise RuntimeError("network forbidden after pack preparation")
sys.addaudithook(deny)
for name in ("ne_50m_land","ne_10m_land"):
    root=create_example(out/name,seconds=1)
    a,_=install(out/"packs"/name,root,name,"opening")
    result=a.compile(0,"draft")
    (out/(name+".png")).write_bytes(render_frame(result.display))
    (out/(name+".json")).write_bytes(canonical(result.metadata))
