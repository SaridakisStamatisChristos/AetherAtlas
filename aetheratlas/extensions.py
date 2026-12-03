"""Explicit, trusted, local-only extension protocol v1.

Only the operator selects executable code. Project files never select or
load extensions. Isolated interpreter and bounded I/O are fault containment,
not a security sandbox for hostile code. V1 accepts stdlib-only readers.
"""
from pathlib import Path
import json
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
    if obj["capability"]!="data-reader":
        fail("unsupported extension capability; v1 implements data-reader")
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


def convert(manifest,approved_sha256,data,*,timeout=10):
    if not isinstance(data,bytes) or len(data)>MAX_INPUT:
        fail("extension input exceeds byte limit or invalid type")
    if type(timeout) not in (int,float) or not 0<timeout<=60:
        fail("invalid extension timeout")
    info,code=load_manifest(manifest,approved_sha256)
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
        if not isinstance(value,dict) or value.get("type")!="FeatureCollection" or not isinstance(value.get("features"),list):
            fail("extension must return a GeoJSON FeatureCollection")
        result=canonical(value)
        if len(result)>MAX_OUTPUT:
            fail("canonical extension output exceeds byte limit")
        return result,{"extension_id":info["id"],"extension_version":info["version"],
                       "manifest_sha256":approved_sha256,"script_sha256":info["sha256"],
                       "input_sha256":sha(data),"output_sha256":sha(result)}


def configure(sub):
    ext=sub.add_parser("extension",help="explicit trusted local data-reader extension")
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


def execute(args):
    if args.extension_command=="verify":
        info,_=load_manifest(args.manifest,args.approved_sha256)
        return info
    from .workspace import Workspace
    raw=bounded_read(args.file,MAX_INPUT)
    store=Workspace(args.workspace)
    _,rev=store.snapshot()
    result,evidence=convert(args.manifest,args.approved_sha256,raw)
    # The existing validated, revision-checked GeoJSON import is the only
    # mutation path. A failed conversion cannot modify the workspace.
    atlas,rev=store.import_geojson(result,args.id,args.source,args.role,rev)
    return {**evidence,"revision":rev,"project":atlas.project.id}
