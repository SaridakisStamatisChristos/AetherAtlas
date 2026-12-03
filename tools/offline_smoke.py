"""Build a real wheelhouse and prove installed CLI runs without package/network services."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT=Path.cwd().resolve()
OUT=ROOT/"verification-output"
OUT.mkdir(exist_ok=True)
WHEELHOUSE=OUT/"wheelhouse"
WHEELHOUSE.mkdir(exist_ok=True)
wheel=next((ROOT/"dist").glob("aetheratlas-*.whl"))

def run(args,**kw):
    subprocess.run([str(x) for x in args],check=True,**kw)

# The only online phase: explicit dependency acquisition for this platform.
run([sys.executable,"-m","pip","download","--only-binary=:all:","-c",ROOT/"requirements-lock.txt",
     "-d",WHEELHOUSE,wheel])
with tempfile.TemporaryDirectory(prefix="atlas-wheel-smoke-") as temp:
    temp=Path(temp)
    venv=temp/"venv"
    run([sys.executable,"-m","venv",venv])
    python=venv/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    run([python,"-m","pip","install","--no-index","--find-links",WHEELHOUSE,"aetheratlas==0.1.0"],cwd=temp)
    run([python,"-m","pip","check"],cwd=temp)
    # Block Python-level DNS and outbound socket connections during core runtime.
    # This is not an OS-level air-gap certification; FFmpeg is separately protocol-restricted.
    guard="""
import sys
def deny(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr'):
        raise RuntimeError('network forbidden in offline runtime smoke')
sys.addaudithook(deny)
from aetheratlas.cli import main
raise SystemExit(main(sys.argv[1:]))
"""
    env=dict(os.environ,PROJ_NETWORK="OFF",PIP_NO_INDEX="1")
    def cli(*args):
        run([python,"-I","-c",guard,*args],cwd=temp,env=env)
    cli("doctor")
    cli("examples","list")
    cli("new","test-project")
    project=temp/"test-project/project.json"
    d=json.loads(project.read_text(encoding="utf-8"))
    d["title"]="Offline installed wheel / Αθήνα"
    d["settings"]["frames"]=24
    d["settings"]["width"]=640
    d["settings"]["height"]=360
    scene=d["scenes"][0]
    scene["end_frame"]=24
    for track in scene["tracks"]:
        track["keys"][-1]["frame"]=23
    for overlay in scene["overlays"]:
        overlay["end_frame"]=24
    project.write_text(json.dumps(d,ensure_ascii=False),encoding="utf-8")
    cli("validate","test-project","--strict")
    cli("render","test-project","--frame","12","--out","still.png")
    cli("render","test-project","--frame","12","--format","svg","--out","still.svg")
    cli("video","test-project","--profile","native")
    cli("video","test-project","--profile","native","--resume")
    cli("package","test-project","--out","workspace.zip")
    for p in (temp/"still.png",temp/"still.svg",temp/"workspace.zip"):
        assert p.is_file() and p.stat().st_size>0
    run([python,"-I","-c","from aetheratlas.segment import read_segment; from pathlib import Path; s=read_segment(next(Path('test-project/exports').glob('*.segment.json'))); assert s.frames==24"],cwd=temp,env=env)
    (OUT/"offline-smoke.txt").write_text("Installed wheel in fresh venv from platform wheelhouse with --no-index. Doctor/new/edit/strict validate/PNG/SVG/real H264/resume/package/segment verification passed with Python DNS/connect audit guard.\n",encoding="utf-8")
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(WHEELHOUSE.iterdir()) if p.is_file()}
(OUT/"wheelhouse-sha256.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
