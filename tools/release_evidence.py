"""Produce actual offline sample films, measured frame performance and portable segments."""
from pathlib import Path
import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import statistics
import time
from aetheratlas.demo import EXAMPLES,create_example
from aetheratlas.geo import load_features
from aetheratlas.scene import Atlas
from aetheratlas.render import render_frame
from aetheratlas.video import render_video,encoder_version
from aetheratlas.segment import read_segment
from aetheratlas.workspace import package_workspace

def percentile(values,q):
    seq=sorted(values)
    return seq[min(len(seq)-1,max(0,int(len(seq)*q+.999)-1))]

def memory_bytes():
    if os.name!="nt":
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1024 if platform.system()=="Linux" else 1)
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(s,ctypes.c_size_t) for s in
          ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    c=Counters()
    c.cb=ctypes.sizeof(c)
    ctypes.windll.kernel32.GetCurrentProcess.restype=wintypes.HANDLE
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    ctypes.windll.psapi.GetProcessMemoryInfo.restype=wintypes.BOOL
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(),ctypes.byref(c),c.cb):
        raise OSError("GetProcessMemoryInfo failed")
    return int(c.PeakWorkingSetSize)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--full-sample",action="store_true")
    args=parser.parse_args()
    output=Path("verification-output").resolve()
    output.mkdir(exist_ok=True)
    sample=output/"sample-projects"
    sample.mkdir(exist_ok=True)
    proofs=[]
    for name in EXAMPLES:
        root=create_example(sample/name,name)
        atlas=Atlas(root)
        for f in (0,atlas.project.settings.frames//2,atlas.project.settings.frames-1):
            scene=atlas.compile(f,"draft")
            render_frame(scene.display)
        if name in ("mediterranean-passages","trade-network"):
            if name=="mediterranean-passages" and args.full_sample:
                render_root=root
            else:
                render_root=create_example(output/(name+"-short"),name,seconds=2)
            start=time.perf_counter()
            out,manifest=render_video(render_root,"hd")
            elapsed=time.perf_counter()-start
            segment=read_segment(out.with_suffix(".segment.json"))
            proofs.append({"name":name,"frames":segment.frames,"width":segment.width,"height":segment.height,
                           "duration":segment.duration.model_dump(),"seconds":elapsed,"sha256":manifest["mp4_sha256"]})
            dest=output/"sample-media"/name
            dest.mkdir(parents=True,exist_ok=True)
            for path in out.parent.iterdir():
                if path.is_file():
                    shutil.copyfile(path,dest/path.name)
    root=sample/"mediterranean-passages"
    start=time.perf_counter()
    a=Atlas(root)
    cold=time.perf_counter()-start
    feature_count=sum(len(f) for f in a.data.values())
    vertex_count=sum(load_features(root/d.path,bundled=d.id=="base")[1] for d in a.project.datasets)
    measurements={}
    for profile in ("draft","hd"):
        render_frame(a.compile(0,profile).display)
        timings=[]
        for i in range(24):
            frame=(i*17)%a.project.settings.frames
            t=time.perf_counter()
            render_frame(a.compile(frame,profile).display)
            timings.append((time.perf_counter()-t)*1000)
        measurements[profile]={"samples_ms":timings,"p50_ms":statistics.median(timings),"p95_ms":percentile(timings,.95)}
    package_workspace(root,output/"mediterranean-workspace.zip")
    cpu=platform.processor()
    if not cpu and Path("/proc/cpuinfo").exists():
        cpu=next((x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),"unknown")
    result={"platform":platform.platform(),"cpu":cpu,"logical_cpus":os.cpu_count(),"python":platform.python_version(),
            "dependencies":{m:importlib.metadata.version(m) for m in ("aetheratlas","skia-python","shapely","pyproj","pydantic","numpy")},
            "encoder":encoder_version(),"features":feature_count,"vertices":vertex_count,"cold_import_seconds":cold,
            "seed":a.project.settings.seed,"measurements":measurements,"peak_python_process_rss_bytes":memory_bytes(),"videos":proofs}
    (output/"benchmark.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))

if __name__=="__main__":
    main()
