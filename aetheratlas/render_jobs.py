"""Content-addressed local research frame jobs. No remote worker or network API.

A job's immutable specification is approved by SHA-256. A snapshot stores the
exact project and declared datasets/audio, separate from mutable source files.
Workers render disjoint frame ranges in isolated local processes; atomic per-
frame records enable repair/resume. Hashes detect corruption, not malicious
rewriting by a trusted local operator with filesystem access.
"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import importlib.metadata
import json
import multiprocessing
import os
import platform
import shutil
import sys
import time

from .project import (AtlasError,MAX_DATA,MAX_JSON,atomic_write,canonical,check_assets,
                      fail,file_sha,local_path,read_json,sha)
from .scene import Atlas
from .render import render_frame,path_backend
from .video import locked_job

VERSION=1
PROFILES=("low","draft","native","hd")
MAX_WORKERS=4
MAX_FRAMES=10000


def runtime():
    return {"python":platform.python_version(),"platform":platform.platform(),
            "dependencies":{name:importlib.metadata.version(name) for name in
                ("aetheratlas","skia-python","shapely","pyproj","numpy","fonttools","Pillow")},
            "code":{p.name:file_sha(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
            "assets":check_assets()}


def checked_path(root,name,*,exists=True):
    path=local_path(root,name,exists=exists)
    # No symlink components, including dangling links; job artifacts must
    # remain inside the job directory and cannot alias another output.
    current=Path(root)
    for part in name.split("/"):
        current=current/part
        if current.is_symlink():
            fail("symlink in render job")
    return path


def input_files(atlas):
    files={d.path:d.sha256 for d in atlas.project.datasets}
    if atlas.project.narration:
        path=atlas.project.narration
        digest=file_sha(local_path(atlas.root,path))
        if path in files and files[path]!=digest:
            fail("conflicting snapshot input digest")
        files[path]=digest
    if "project.json" in files:
        fail("snapshot input collides with project.json")
    # Windows filename comparison is case-insensitive.
    names=["project.json",*files]
    if len({n.casefold() for n in names})!=len(names):
        fail("case-insensitive snapshot input collision")
    return files


def prepare(workspace,destination,*,profile="draft",start=0,end=None):
    if profile not in PROFILES:
        fail("invalid render job profile")
    atlas=Atlas(workspace)
    if end is None:
        end=atlas.project.settings.frames
    if type(start) is not int or type(end) is not int or not 0<=start<end<=atlas.project.settings.frames or end-start>MAX_FRAMES:
        fail("invalid or oversized render frame range")
    root=Path(destination).absolute()
    if root.exists() or root.is_symlink():
        fail("render job destination already exists")
    root.parent.mkdir(parents=True,exist_ok=True)
    root.mkdir(exist_ok=False)
    try:
        snap=root/"snapshot"
        snap.mkdir()
        (root/"frames").mkdir()
        project=canonical(atlas.project)
        if len(project)>MAX_JSON:
            fail("snapshot project exceeds byte limit")
        atomic_write(snap/"project.json",project,overwrite=False)
        files=input_files(atlas)
        for name,digest in sorted(files.items()):
            source=local_path(atlas.root,name)
            with source.open("rb") as stream:
                raw=stream.read(MAX_DATA+1)
            if len(raw)>MAX_DATA or sha(raw)!=digest:
                fail("snapshot input changed during copy")
            atomic_write(checked_path(snap,name,exists=False),raw,overwrite=False)
        files["project.json"]=sha(project)
        frozen=Atlas(snap)
        if frozen.project_hash!=atlas.project_hash:
            fail("snapshot project mismatch")
        spec={"schema_version":VERSION,"project_sha256":atlas.project_hash,
              "files":files,"runtime":runtime(),"profile":profile,
              "start_frame":start,"end_frame":end,"path_backend":"reference"}
        raw=canonical(spec)
        atomic_write(root/"job.json",raw,overwrite=False)
        return {"job_sha256":sha(raw),"frame_count":end-start,"path":str(root)}
    except Exception:
        shutil.rmtree(root)
        raise


def load(root,approved_sha256):
    root=Path(root).resolve(strict=True)
    manifest=checked_path(root,"job.json")
    if manifest.stat().st_size>MAX_JSON:
        fail("render job manifest exceeds byte limit")
    raw=manifest.read_bytes()
    if sha(raw)!=approved_sha256:
        fail("render job manifest SHA-256 mismatch")
    spec=read_json(manifest)
    if not isinstance(spec,dict) or set(spec)!={"schema_version","project_sha256","files","runtime","profile","start_frame","end_frame","path_backend"}:
        fail("invalid render job manifest")
    if type(spec["schema_version"]) is not int or spec["schema_version"]!=VERSION or spec["profile"] not in PROFILES or spec["path_backend"]!="reference":
        fail("incompatible render job contract")
    if spec["runtime"]!=runtime():
        fail("render job runtime identity mismatch")
    snap=root/"snapshot"
    if snap.is_symlink() or not snap.is_dir() or (root/"frames").is_symlink() or not (root/"frames").is_dir():
        fail("invalid render job directory")
    atlas=Atlas(snap)
    expected=input_files(atlas)
    expected["project.json"]=sha(canonical(atlas.project))
    if spec["files"]!=expected or spec["project_sha256"]!=atlas.project_hash:
        fail("snapshot manifest input mismatch")
    for name,digest in expected.items():
        path=checked_path(snap,name)
        if path.stat().st_size>(MAX_JSON if name=="project.json" else MAX_DATA) or file_sha(path)!=digest:
            fail("snapshot file SHA-256 mismatch")
    start,end=spec["start_frame"],spec["end_frame"]
    if type(start) is not int or type(end) is not int or not 0<=start<end<=atlas.project.settings.frames or end-start>MAX_FRAMES:
        fail("invalid render job range")
    return root,spec,atlas


def partition(start,end,workers):
    if type(workers) is not int or not 1<=workers<=MAX_WORKERS:
        fail("worker count must be an integer from 1 to 4")
    n=end-start
    if n<1:
        fail("empty frame range")
    count=min(n,workers)
    return [(start+n*i//count,start+n*(i+1)//count) for i in range(count)]


def locations(root,frame):
    stem=f"frames/{frame:08d}"
    return tuple(checked_path(root,stem+suffix,exists=False) for suffix in (".png",".scene.json",".record.json"))


def record(root,frame,digest):
    png,metadata,receipt=locations(root,frame)
    if not all(p.is_file() for p in (png,metadata,receipt)):
        return None
    try:
        obj=read_json(receipt)
        if not isinstance(obj,dict) or set(obj)!={"job_sha256","frame","png_sha256","scene_sha256"}:
            return None
        if obj["job_sha256"]!=digest or type(obj["frame"]) is not int or obj["frame"]!=frame:
            return None
        if png.stat().st_size>MAX_DATA or metadata.stat().st_size>MAX_JSON:
            return None
        if obj["png_sha256"]!=file_sha(png) or obj["scene_sha256"]!=file_sha(metadata):
            return None
        return obj
    except (OSError,ValueError,TypeError):
        return None


def render_one(atlas,frame,profile):
    with path_backend("reference"):
        scene=atlas.compile(frame,profile)
        return render_frame(scene.display),canonical(scene.metadata)


def peak_rss_bytes():
    if os.name!="nt":
        import resource
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(rss*(1024 if platform.system()=="Linux" else 1))
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(s,ctypes.c_size_t) for s in
          ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage",
           "QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    c=Counters()
    c.cb=ctypes.sizeof(c)
    ctypes.windll.kernel32.GetCurrentProcess.restype=wintypes.HANDLE
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    ctypes.windll.psapi.GetProcessMemoryInfo.restype=wintypes.BOOL
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(),ctypes.byref(c),c.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return int(c.PeakWorkingSetSize)


def run_range(root,digest,start,end):
    root,spec,atlas=load(root,digest)
    if not spec["start_frame"]<=start<end<=spec["end_frame"]:
        fail("worker range outside job")
    rendered=reused=0
    for frame in range(start,end):
        if record(root,frame,digest) is not None:
            reused+=1
            continue
        png,meta,receipt=locations(root,frame)
        # Invalidate receipt before replacing either payload; interruption can
        # only leave an incomplete frame, never a falsely completed one.
        receipt.unlink(missing_ok=True)
        data,metadata=render_one(atlas,frame,spec["profile"])
        if len(data)>MAX_DATA or len(metadata)>MAX_JSON:
            fail("rendered frame exceeds byte limit")
        atomic_write(png,data)
        atomic_write(meta,metadata)
        atomic_write(receipt,canonical({"job_sha256":digest,"frame":frame,
            "png_sha256":sha(data),"scene_sha256":sha(metadata)}),overwrite=False)
        rendered+=1
    return {"start":start,"end":end,"rendered":rendered,"reused":reused,"pid":os.getpid(),"peak_rss_bytes":peak_rss_bytes()}


def verify_frames(root,digest,spec):
    rows=[]
    for frame in range(spec["start_frame"],spec["end_frame"]):
        obj=record(root,frame,digest)
        if obj is None:
            fail(f"missing or corrupt frame: {frame}")
        rows.append(obj)
    expected={f"{i:08d}{suffix}" for i in range(spec["start_frame"],spec["end_frame"])
              for suffix in (".png",".scene.json",".record.json")}
    if {p.name for p in (root/"frames").iterdir()}!=expected:
        fail("unexpected frame artifacts")
    return {"job_sha256":digest,"frame_count":len(rows),"frames":rows,
            "frame_set_sha256":sha(canonical(rows))}


def run(root,approved_sha256,*,workers=1):
    root,spec,_=load(root,approved_sha256)
    ranges=partition(spec["start_frame"],spec["end_frame"],workers)
    with locked_job(checked_path(root,"job.lock",exists=False)):
        # Revalidate after acquiring lock. No other local run may publish
        # frames concurrently. Snapshot is never modified by the workers.
        root,spec,_=load(root,approved_sha256)
        summary_path=checked_path(root,"result.json",exists=False)
        summary_path.unlink(missing_ok=True)
        started=time.perf_counter()
        if len(ranges)==1:
            reports=[run_range(root,approved_sha256,*ranges[0])]
        else:
            with ProcessPoolExecutor(max_workers=len(ranges),mp_context=multiprocessing.get_context("spawn")) as pool:
                futures=[pool.submit(run_range,root,approved_sha256,a,b) for a,b in ranges]
                reports=[f.result() for f in futures]
        root,spec,_=load(root,approved_sha256)
        summary=verify_frames(root,approved_sha256,spec)
        if sum(r["rendered"]+r["reused"] for r in reports)!=summary["frame_count"]:
            fail("worker coverage mismatch")
        result={**summary,"workers":len(ranges),"ranges":reports,"elapsed_seconds":time.perf_counter()-started}
        atomic_write(summary_path,canonical(result))
        return result


def verify(root,approved_sha256):
    root,spec,_=load(root,approved_sha256)
    with locked_job(checked_path(root,"job.lock",exists=False)):
        root,spec,_=load(root,approved_sha256)
        return verify_frames(root,approved_sha256,spec)


def configure(sub):
    job=sub.add_parser("render-job",help="immutable local CPU frame jobs")
    commands=job.add_subparsers(dest="job_command",required=True)
    create=commands.add_parser("prepare")
    create.add_argument("workspace")
    create.add_argument("destination",type=Path)
    create.add_argument("--profile",choices=PROFILES,default="draft")
    create.add_argument("--start",type=int,default=0)
    create.add_argument("--end",type=int)
    for name in ("run","verify"):
        command=commands.add_parser(name)
        command.add_argument("job",type=Path)
        command.add_argument("--approved-sha256",required=True)
        if name=="run":
            command.add_argument("--workers",type=int,default=1)


def execute(args):
    if args.job_command=="prepare":
        return prepare(args.workspace,args.destination,profile=args.profile,start=args.start,end=args.end)
    if args.job_command=="run":
        return run(args.job,args.approved_sha256,workers=args.workers)
    return verify(args.job,args.approved_sha256)
