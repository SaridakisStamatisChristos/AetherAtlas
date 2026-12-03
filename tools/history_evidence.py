"""Actual natural CLI invocation, offline pack replay and comparison proof."""
from pathlib import Path
import json
import os
import subprocess
import sys
from aetheratlas.project import file_sha,canonical
from aetheratlas.history_demo import demo_query
from aetheratlas.history_store import LabStore
from aetheratlas.evidence import EvidenceGraph
from PIL import Image

out=Path("verification-h").resolve()
out.mkdir(exist_ok=True)
guard="""
import sys
sys.stdout.reconfigure(encoding='utf-8')
def deny(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr'):
        raise RuntimeError('network forbidden during historical runtime proof')
sys.addaudithook(deny)
from aetheratlas.cli import main
raise SystemExit(main(sys.argv[1:]))
"""
def cli(*args):
    run=subprocess.run([sys.executable,"-I","-c",guard,*map(str,args)],check=True,stdout=subprocess.PIPE,env=dict(os.environ,PROJ_NETWORK="OFF"))
    return run.stdout.decode("utf-8")
root=out/"curated-athens";replayed=out/"replayed-athens"
initial=json.loads(cli("history","demo",root))
query=json.loads(cli("history","query",root))
assert len(query["views"])==2 and query["claim_count"]==8
pack=out/"athens-1896.history.zip"
cli("history","pack",root,"--out",pack)
cli("new",replayed,"--template","archival-dossier")
original=file_sha(replayed/"project.json")
cli("history","replay",replayed,pack)
assert file_sha(replayed/"project.json")==original
assert canonical(LabStore(root).snapshot()[0])==canonical(LabStore(replayed).snapshot()[0])
cli("history","pack",replayed,"--out",out/"replayed.history.zip")
assert file_sha(pack)==file_sha(out/"replayed.history.zip")
one=json.loads(cli("history","view",root,"--out",out/"athens-comparison"))
two=json.loads(cli("history","view",replayed,"--out",out/"replayed-comparison"))
assert one==two
assert one["files"]["comparison.png"]["sha256"]==file_sha(out/"athens-comparison/comparison.png")
im=Image.open(out/"athens-comparison/comparison.png");assert im.width==1600 and im.height>700
audit=EvidenceGraph(LabStore(root).snapshot()[0]).audit()
report={"lab_sha256":initial["revision"],"pack_sha256":file_sha(pack),"replay_pack_equal":True,
        "comparison_sha256":one["files"]["comparison.png"]["sha256"],"comparison_width":im.width,"comparison_height":im.height,
        "claims":query["claim_count"],"views":len(query["views"]),"disputes":query["dispute_groups"],"issues":audit["issues"],
        "network":"Python socket/DNS guard and PROJ_NETWORK=OFF","qualification":"small source-cited curated demo, not universal historical coverage"}
(out/"history-evidence.json").write_bytes(canonical(report))
print(json.dumps(report,ensure_ascii=True))
