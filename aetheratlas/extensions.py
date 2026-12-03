"""Explicit, trusted, local-only extension protocol v1.

Only the operator selects executable code. Project files never select or
load extensions. Isolated interpreter and bounded I/O are fault containment,
not a security sandbox for hostile code. V1 accepts stdlib-only readers.
"""
from pathlib import Path
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from threading import Thread

from .project import canonical,fail,sha,unique_pairs

API_VERSION=1
MAX_MANIFEST=64*1024
MAX_SCRIPT=1024*1024
MAX_INPUT=10*1024*1024
MAX_OUTPUT=10*1024*1024


def bounded_read(path,limit):
    with Path(path).open("rb") as stream:
        raw=stream.read(limit+1)
    if len(raw)>limit:
        fail("extension file exceeds byte limit")
    return raw


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs,
                          parse_constant=lambda value:fail("nonfinite extension JSON"))
    except (ValueError,UnicodeError,RecursionError) as exc:
        fail(f"invalid extension JSON: {exc}")


def load_manifest(path,approved_sha256):
    path=Path(path).resolve(strict=True)
    raw=bounded_read(path,MAX_MANIFEST)
    if sha(raw)!=approved_sha256:
        fail("extension manifest does not match operator-approved SHA-256")
    obj=decode(raw)
    fields={"api_version","id","version","capability","enabled","dependencies","entry","sha256"}
    if not isinstance(obj,dict) or set(obj)!=fields:
        fail("invalid extension manifest fields")
    if type(obj["api_version"]) is not int or obj["api_version"]!=API_VERSION:
        fail("incompatible extension API version")
    if not isinstance(obj["id"],str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}",obj["id"]):
        fail("invalid extension id")
    if not isinstance(obj["version"],str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",obj["version"]):
        fail("invalid extension version")
    if obj["enabled"] is not True:
        fail("extension is disabled")
    if obj["capability"] not in ("data-reader","projection","render-component"):
        fail("unsupported extension capability")
    if obj["dependencies"]!={"python":">=3.11,<3.13","third_party":[]}:
        fail("unsupported extension dependencies; v1 requires Python stdlib only")
    if not (3,11)<=sys.version_info[:2]<(3,13):
        fail("incompatible Python version")
    if not isinstance(obj["entry"],str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.py",obj["entry"]):
        fail("extension entry must be a local Python filename")
    script=(path.parent/obj["entry"]).resolve(strict=True)
    if script.parent!=path.parent:
        fail("extension entry escapes manifest directory")
    code=bounded_read(script,MAX_SCRIPT)
    if not isinstance(obj["sha256"],str) or sha(code)!=obj["sha256"]:
        fail("extension script SHA-256 mismatch")
    return obj,code


def invoke(manifest,approved_sha256,data,*,capability,timeout=10):
    if not isinstance(data,bytes) or len(data)>MAX_INPUT:
        fail("extension input exceeds byte limit or invalid type")
    if type(timeout) not in (int,float) or not 0<timeout<=60:
        fail("invalid extension timeout")
    info,code=load_manifest(manifest,approved_sha256)
    if info["capability"]!=capability:
        fail("extension capability mismatch")
    # Copy approved bytes, not a mutable path, to the subprocess.
    with tempfile.TemporaryDirectory(prefix="atlas-extension-") as directory:
        root=Path(directory)
        script=root/"reader.py"
        script.write_bytes(code)
        request=root/"input.bin"
        request.write_bytes(data)
        env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","TEMP","TMP") if k in os.environ}
        output=bytearray()
        overflow=[]
        with request.open("rb") as inp, subprocess.Popen(
            [sys.executable,"-I","-S","-B",str(script)],cwd=root,env=env,
            stdin=inp,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            shell=False) as proc:
            def drain():
                while True:
                    chunk=proc.stdout.read(65536)
                    if not chunk:
                        return
                    if len(output)+len(chunk)>MAX_OUTPUT:
                        overflow.append(True)
                        proc.kill()
                        return
                    output.extend(chunk)
            reader=Thread(target=drain,daemon=True)
            reader.start()
            timed_out=False
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                timed_out=True
                proc.kill()
                proc.wait()
            reader.join(timeout=2)
            if reader.is_alive():
                fail("extension output did not close; child process inheritance is unsupported")
            if timed_out:
                fail("extension timed out")
            if overflow:
                fail("extension output exceeds byte limit")
            if proc.returncode:
                fail(f"extension process failed with exit code {proc.returncode}")
        value=decode(bytes(output))
        result=canonical(value)
        if len(result)>MAX_OUTPUT:
            fail("canonical extension output exceeds byte limit")
        return value,{"extension_id":info["id"],"extension_version":info["version"],
                       "manifest_sha256":approved_sha256,"script_sha256":info["sha256"],
                       "input_sha256":sha(data),"output_sha256":sha(result)}


def convert(manifest,approved_sha256,data,*,timeout=10):
    value,proof=invoke(manifest,approved_sha256,data,capability="data-reader",timeout=timeout)
    if not isinstance(value,dict) or value.get("type")!="FeatureCollection" or not isinstance(value.get("features"),list):
        fail("extension must return a GeoJSON FeatureCollection")
    return canonical(value),proof


def number(value,lo,hi):
    if type(value) not in (int,float) or not lo<=value<=hi or not math.isfinite(value):
        fail("extension numeric value outside permitted domain")
    return float(value)


def pairs(value,xmax,ymax):
    if not isinstance(value,list) or not 1<=len(value)<=100000:
        fail("extension coordinate count outside limit")
    result=[]
    for p in value:
        if not isinstance(p,list) or len(p)!=2:
            fail("extension coordinate must be a pair")
        result.append([number(p[0],-xmax,xmax),number(p[1],-ymax,ymax)])
    return result


def project_points(manifest,approved_sha256,points,*,direction="forward",timeout=10):
    # CRS84 longitude/latitude degrees -> declared projected metres.
    # This is an explicit research transform, not a native scene projection.
    if direction not in ("forward","inverse"):
        fail("invalid extension projection direction")
    source=pairs(points,180,90) if direction=="forward" else pairs(points,1e9,1e9)
    request={"api_version":1,"direction":direction,"coordinates":source}
    value,proof=invoke(manifest,approved_sha256,canonical(request),capability="projection",timeout=timeout)
    if not isinstance(value,dict) or set(value)!={"coordinates"}:
        fail("invalid projection extension response")
    target=pairs(value["coordinates"],1e9,1e9) if direction=="forward" else pairs(value["coordinates"],180,90)
    if len(target)!=len(source):
        fail("projection extension changed coordinate count")
    return {"direction":direction,"input_units":"degrees" if direction=="forward" else "metres",
            "output_units":"metres" if direction=="forward" else "degrees",
            "coordinates":target,"provenance":proof}


def component_elements(value,width,height):
    from .render import rect,circle,line,text
    if not isinstance(value,dict) or set(value)!={"elements"} or not isinstance(value["elements"],list) or len(value["elements"])>1000:
        fail("invalid render component response")
    def color(v):
        if not isinstance(v,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",v):
            fail("render component color must be RGB hex")
        return v
    def x(v): return number(v,0,width)
    def y(v): return number(v,0,height)
    result=[]
    for e in value["elements"]:
        if not isinstance(e,dict):
            fail("invalid render component element")
        kind=e.get("kind")
        if kind=="rect" and set(e)=={"kind","x","y","width","height","fill"}:
            a,b,w,h=x(e["x"]),y(e["y"]),x(e["width"]),y(e["height"])
            if w<=0 or h<=0 or a+w>width or b+h>height:
                fail("render component rectangle outside plate")
            result.append(rect(a,b,w,h,color(e["fill"])))
        elif kind=="circle" and set(e)=={"kind","x","y","radius","fill"}:
            a,b,r=x(e["x"]),y(e["y"]),number(e["radius"],0,min(width,height)/2)
            if r<=0 or a-r<0 or a+r>width or b-r<0 or b+r>height:
                fail("render component circle outside plate")
            result.append(circle(a,b,r,color(e["fill"])))
        elif kind=="line" and set(e)=={"kind","x1","y1","x2","y2","stroke","width"}:
            result.append(line(x(e["x1"]),y(e["y1"]),x(e["x2"]),y(e["y2"]),
                               color(e["stroke"]),number(e["width"],.1,20)))
        elif kind=="text" and set(e)=={"kind","x","y","text","size","fill"}:
            if not isinstance(e["text"],str) or not 1<=len(e["text"])<=160:
                fail("invalid render component text")
            result.append(text(x(e["x"]),y(e["y"]),e["text"],number(e["size"],6,72),color(e["fill"])))
        else:
            fail("unknown or malformed render component primitive")
    return tuple(result)


def render_component(manifest,approved_sha256,workspace,frame,profile="draft",*,timeout=10):
    from .scene import Atlas
    from .render import DisplayList,render_frame
    atlas=Atlas(workspace)
    compiled=atlas.compile(frame,profile)
    display=compiled.display
    request={"api_version":1,"width":display.width,"height":display.height,"frame":frame,
             "scene":compiled.metadata}
    value,proof=invoke(manifest,approved_sha256,canonical(request),capability="render-component",timeout=timeout)
    elements=component_elements(value,display.width,display.height)
    # Render a separate transparent overlay; never alter core scene or claims.
    overlay=DisplayList(display.width,display.height,"Extension overlay",(),elements)
    data=render_frame(overlay)
    return data,{**proof,"project_sha256":atlas.project_hash,"frame":frame,
                 "base_display_sha256":sha(display.svg()),"overlay_png_sha256":sha(data),
                 "qualification":"Operator-selected extension overlay; not independently validated geographic or historical evidence."}


def configure(sub):
    ext=sub.add_parser("extension",help="explicit trusted local extensions")
    commands=ext.add_subparsers(dest="extension_command",required=True)
    verify=commands.add_parser("verify")
    verify.add_argument("manifest",type=Path)
    verify.add_argument("--approved-sha256",required=True)
    run=commands.add_parser("import")
    run.add_argument("manifest",type=Path)
    run.add_argument("workspace")
    run.add_argument("file",type=Path)
    run.add_argument("--approved-sha256",required=True)
    run.add_argument("--id",required=True)
    run.add_argument("--source",required=True)
    run.add_argument("--role",choices=["modern-basemap","historical","illustrative","thematic"],default="illustrative")
    p=commands.add_parser("project")
    p.add_argument("manifest",type=Path)
    p.add_argument("file",type=Path)
    p.add_argument("--approved-sha256",required=True)
    p.add_argument("--direction",choices=["forward","inverse"],default="forward")
    p.add_argument("--out",type=Path,required=True)
    r=commands.add_parser("overlay")
    r.add_argument("manifest",type=Path)
    r.add_argument("workspace")
    r.add_argument("--approved-sha256",required=True)
    r.add_argument("--frame",type=int,default=0)
    r.add_argument("--profile",choices=["low","draft","native","hd"],default="draft")
    r.add_argument("--out",type=Path,required=True)


def execute(args):
    if args.extension_command=="verify":
        info,_=load_manifest(args.manifest,args.approved_sha256)
        return info
    from .project import atomic_write
    if args.extension_command=="project":
        result=project_points(args.manifest,args.approved_sha256,decode(bounded_read(args.file,MAX_INPUT)),direction=args.direction)
        atomic_write(args.out,canonical(result),overwrite=False)
        return result["provenance"]
    if args.extension_command=="overlay":
        data,proof=render_component(args.manifest,args.approved_sha256,args.workspace,args.frame,args.profile)
        sidecar=args.out.with_suffix(args.out.suffix+".json")
        if args.out.exists() or sidecar.exists():
            fail("extension output already exists")
        atomic_write(args.out,data,overwrite=False)
        atomic_write(sidecar,canonical(proof),overwrite=False)
        return proof
    from .workspace import Workspace
    raw=bounded_read(args.file,MAX_INPUT)
    store=Workspace(args.workspace)
    _,rev=store.snapshot()
    result,evidence=convert(args.manifest,args.approved_sha256,raw)
    # The existing validated, revision-checked GeoJSON import is the only
    # mutation path. A failed conversion cannot modify the workspace.
    atlas,rev=store.import_geojson(result,args.id,args.source,args.role,rev)
    return {**evidence,"revision":rev,"project":atlas.project.id}
