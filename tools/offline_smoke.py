"""Build a real wheelhouse and prove installed CLI runs without package/network services."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile

CAMPAIGN_L="--campaign-l" in sys.argv
CAMPAIGN_K=CAMPAIGN_L or "--campaign-k" in sys.argv
CAMPAIGN_J=CAMPAIGN_K or "--campaign-j" in sys.argv
CAMPAIGN_I=CAMPAIGN_J or "--campaign-i" in sys.argv
CAMPAIGN_H=CAMPAIGN_I or "--campaign-h" in sys.argv
CAMPAIGN_G=CAMPAIGN_H or "--campaign-g" in sys.argv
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
     "-d",WHEELHOUSE,str(wheel)+"[terrain,print]" if CAMPAIGN_G else wheel])
with tempfile.TemporaryDirectory(prefix="atlas-wheel-smoke-") as temp:
    temp=Path(temp)
    venv=temp/"venv"
    run([sys.executable,"-m","venv",venv])
    python=venv/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    run([python,"-m","pip","install","--no-index","--find-links",WHEELHOUSE,"aetheratlas[terrain,print]==0.1.0" if CAMPAIGN_G else "aetheratlas==0.1.0"],cwd=temp)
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
    if CAMPAIGN_G:
        cli("pack","list")
        cli("render","test-project","--profile","draft","--lod-pixels",".5","--out","lod.png")
        # Reproduce the actual Windows redirected-console failure on every OS,
        # under the same isolated interpreter and network audit guard.
        legacy_guard="import sys; sys.stdout.reconfigure(encoding=\'cp1252\', errors=\'strict\')"+chr(10)+guard
        result=subprocess.run([str(python),"-I","-c",legacy_guard,"print","test-project","--out","print-output"],
                              cwd=temp,env=env,check=True,stdout=subprocess.PIPE)
        printed=json.loads(result.stdout.decode("cp1252"))
        assert any("Αθήνα" in p.get("title","") for p in printed["pages"])
        manifest=json.loads((temp/"print-output/print.json").read_text(encoding="utf-8"))
        assert printed==manifest
        run([python,"-I","-c","import rasterio,numpy as np; from rasterio.transform import from_origin; d=rasterio.open('dem.tif','w',driver='GTiff',width=4,height=4,count=1,dtype='float32',crs='EPSG:32634',transform=from_origin(500000,4000000,10,10)); d.write(np.arange(16,dtype=np.float32).reshape(4,4),1);d.close()"],cwd=temp,env=env)
        cli("terrain","prepare","dem.tif","terrain-pack","--license","Original synthetic test","--locator","offline fixture","--datum","local test datum")
        cli("terrain","render","terrain-pack","--epsg","32634","--bounds","500000","3999960","500040","4000000","--width","4","--height","4","--out","terrain.png","--contours","5")
        assert (temp/"print-output/atlas.pdf").stat().st_size>0 and (temp/"terrain.png").stat().st_size>0
    if CAMPAIGN_H:
        cli("history","demo","history-demo")
        cli("history","query","history-demo")
        cli("history","pack","history-demo","--out","history-demo.zip")
        cli("new","history-replay","--template","archival-dossier")
        cli("history","replay","history-replay","history-demo.zip")
        cli("history","view","history-replay","--out","history-comparison")
        assert (temp/"history-comparison/comparison.png").stat().st_size>0
    if CAMPAIGN_I:
        cli("analysis","demo","analysis-demo")
        cli("analysis","query","analysis-demo")
        cli("analysis","view","analysis-demo","--out","analysis-view")
        assert (temp/"analysis-view/figure.png").stat().st_size>0
    if CAMPAIGN_J:
        cli("cinema","demo","cinema-demo","--seconds","1")
        cli("cinema","frame","cinema-demo","--frame","24","--out","relief.png")
        cli("cinema","frame","cinema-demo","--frame","48","--format","svg","--transparent","--out","archive.svg")
        cli("cinema","movie","cinema-demo","--shot","plate","--profile","low","--out","cinema-movie","--resume")
        assert (temp/"cinema-movie/film.mp4").stat().st_size>0
    if CAMPAIGN_K:
        cli("exchange","plate","test-project","--frame","12","--profile","low","--transparent","--hold-frames","72","--out","exchange-plate")
        cli("exchange","clip",next((temp/"test-project/exports").glob("*.segment.json")),"--out","exchange-clip")
        # A second clean environment proves the independent adapter has no Atlas dependency.
        adapter_venv=temp/"adapter-venv"
        run([sys.executable,"-m","venv",adapter_venv])
        adapter_python=adapter_venv/("Scripts/python.exe" if os.name=="nt" else "bin/python")
        adapter_wheel=next((ROOT/"dist/adapters").glob("aetheratlas_exchange-*.whl"))
        run([adapter_python,"-m","pip","install","--no-index",adapter_wheel],cwd=temp,env=env)
        run([adapter_python,"-m","pip","check"],cwd=temp,env=env)
        adapter_guard=guard.replace("from aetheratlas.cli import main","from atlas_exchange.cli import main")
        def adapter(*args):
            run([adapter_python,"-I","-c",adapter_guard,*args],cwd=temp,env=env)
        run([adapter_python,"-I","-c","import importlib.util; assert importlib.util.find_spec('aetheratlas') is None"],cwd=temp,env=env)
        adapter("verify","exchange-plate")
        adapter("verify","exchange-clip")
        adapter("align","exchange-plate","--fps","30","--start","7")
        adapter("adapt","exchange-plate","aetherscholar","--out","scholarly-plate")
        adapter("adapt","exchange-clip","aetherscholar","--out","scholarly-clip")
        for name in ("scholarly-plate","scholarly-clip"):
            assert (temp/name/"figure.png").stat().st_size>0
            assert "Source bibliography" in (temp/name/"figure.md").read_text(encoding="utf-8")
        (OUT/"offline-exchange-smoke.txt").write_text("Independent adapter wheel installed with --no-index in clean venv without Atlas. Verified real transparent plate and H264 clip; exact FPS alignment and static/animated scholarly exports under Python DNS/connect audit guard.\n",encoding="utf-8")
    if CAMPAIGN_L:
        cli("render-job","prepare","test-project","frozen-job","--profile","low","--start","0","--end","2")
        digest=hashlib.sha256((temp/"frozen-job/job.json").read_bytes()).hexdigest()
        cli("render-job","run","frozen-job","--approved-sha256",digest)
        cli("render-job","verify","frozen-job","--approved-sha256",digest)
        cli("gpu-globe","--backend","cpu","--size","64","--repeats","1","--out","cpu-globe.png")
        assert (temp/"frozen-job/frames/00000001.png").stat().st_size>0
        assert json.loads((temp/"cpu-globe.png.json").read_text(encoding="utf-8"))["actual_backend"]=="cpu"
        (OUT/"offline-l-smoke.txt").write_text("Installed core wheel: frozen local frame prepare/run/verify and CPU globe command succeeded under Python DNS/connect audit guard. Spawned workers and trusted subprocess extensions tested separately.\n",encoding="utf-8")
    for p in (temp/"still.png",temp/"still.svg",temp/"workspace.zip"):
        assert p.is_file() and p.stat().st_size>0
    run([python,"-I","-c","from aetheratlas.segment import read_segment; from pathlib import Path; s=read_segment(next(Path('test-project/exports').glob('*.segment.json'))); assert s.frames==24"],cwd=temp,env=env)
    (OUT/"offline-smoke.txt").write_text("Installed wheel in fresh venv from platform wheelhouse with --no-index. Doctor/new/edit/strict validate/PNG/SVG/real H264/resume/package/segment verification passed with Python DNS/connect audit guard.\n",encoding="utf-8")
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(WHEELHOUSE.iterdir()) if p.is_file()}
(OUT/"wheelhouse-sha256.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
