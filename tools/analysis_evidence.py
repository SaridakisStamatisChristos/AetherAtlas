"""Natural offline CLI and deterministic output proof for I."""
from pathlib import Path
import csv,json,os,subprocess,sys
from PIL import Image
from aetheratlas.project import canonical,file_sha

out=Path("verification-i").resolve();out.mkdir(exist_ok=True)
guard="""
import sys
sys.stdout.reconfigure(encoding='utf-8')
def deny(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr'):
        raise RuntimeError('network forbidden during analysis proof')
sys.addaudithook(deny)
from aetheratlas.cli import main
raise SystemExit(main(sys.argv[1:]))
"""
def cli(*args):
    return json.loads(subprocess.run([sys.executable,"-I","-c",guard,*map(str,args)],check=True,stdout=subprocess.PIPE,env=dict(os.environ,PROJ_NETWORK="OFF")).stdout.decode("utf-8"))
root=out/"synthetic-demo";doc=cli("analysis","demo",root);original=file_sha(root/"project.json")
q={"time":2005,"compare_time":2010,"selected":"west"};query=out/"query.json";query.write_bytes(canonical(q))
r=cli("analysis","query",root,"--query",query)
a=cli("analysis","view",root,"--query",query,"--out",out/"analysis-view")
b=cli("analysis","view",root,"--query",query,"--out",out/"repeat-view")
assert a==b and file_sha(root/"project.json")==original
with (out/"analysis-view/current.csv").open(newline="",encoding="utf-8") as f:rows=list(csv.DictReader(f))
assert next(v for v in rows if v["region"]=="west")["value"]=="16.0"
assert next(v for v in rows if v["region"]=="east")["value"]==""
assert abs(r["density"]["retained_mass"]-30)<1e-10
assert len(r["vector_join"]["pairs"])==3
assert len(r["flow"]["edges"])==3
im=Image.open(out/"analysis-view/figure.png");assert im.size==(1600,1210)
e={"input_sha256":r["input_sha256"],"query":r["query"],"fixed_bins":r["thematic"]["bins"],"axis_range":r["axis_range"],"mass":r["density"]["retained_mass"],"density_mass_error":r["density"]["absolute_mass_error"],"vector_pairs":len(r["vector_join"]["pairs"]),"flow_edges":len(r["flow"]["edges"]),"repeat_manifest_identical":True,"figure_sha256":file_sha(out/"analysis-view/figure.png"),"figure_size":list(im.size),"qualification":"Synthetic source-labelled fixture; Python DNS/connect audit guard; original film unchanged."}
(out/"analysis-evidence.json").write_bytes(canonical(e));print(json.dumps(e))
