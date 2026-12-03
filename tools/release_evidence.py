"""Produce actual offline sample films, measured frame performance and portable segments."""
from pathlib import Path
import argparse
import importlib.metadata
import json
import math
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
from aetheratlas.workspace import package_workspace, Workspace
from aetheratlas.project import canonical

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
    if args.full_sample:
        draft_root=create_example(output/"camera-draft-10s","mediterranean-passages",seconds=10)
        start=time.perf_counter()
        out,manifest=render_video(draft_root,"draft")
        segment=read_segment(out.with_suffix(".segment.json"))
        assert segment.frames==240
        proofs.append({"name":"camera-draft-10s","frames":segment.frames,"width":segment.width,"height":segment.height,
                       "duration":segment.duration.model_dump(),"seconds":time.perf_counter()-start,"sha256":manifest["mp4_sha256"]})
        dest=output/"sample-media"/"camera-draft-10s"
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
    # Synthetic target-size workload, explicitly illustrative, with exactly
    # 100,100 ring positions in addition to the licensed natural-earth base.
    synthetic=Workspace(create_example(output/"benchmark-dense",seconds=2))
    features=[]
    for i in range(100):
        cx=-5+(i%10)*2.1
        cy=32+(i//10)*1.6
        ring=[[round(cx+.55*math.cos(2*math.pi*j/1000),9),round(cy+.55*math.sin(2*math.pi*j/1000),9)] for j in range(1000)]
        ring.append(ring[0])
        features.append({"type":"Feature","id":f"cell-{i:03d}","properties":{"name":f"Cell {i:03d}"},"geometry":{"type":"Polygon","coordinates":[ring]}})
    _,rev=synthetic.snapshot()
    atlas,rev=synthetic.import_geojson(canonical({"type":"FeatureCollection","features":features}),"dense","illustration","illustrative",rev)
    doc=atlas.project.model_dump(mode="json")
    # Duplicate the existing basemap layer, retaining its exact schema.
    layer=dict(doc["scenes"][0]["layers"][0])
    layer.update(id="dense-overlay",dataset="dense",role="illustrative",status="illustrative",source_ids=["illustration"])
    doc["scenes"][0]["layers"].append(layer)
    atlas,rev=synthetic.save(doc,rev)
    start=time.perf_counter()
    dense=Atlas(synthetic.root)
    dense_cold=time.perf_counter()-start
    dense_measurements={}
    for profile in ("draft","hd"):
        render_frame(dense.compile(0,profile).display)
        timings=[]
        for i in range(24):
            frame=(i*17)%dense.project.settings.frames
            start=time.perf_counter()
            render_frame(dense.compile(frame,profile).display)
            timings.append((time.perf_counter()-start)*1000)
        dense_measurements[profile]={"samples_ms":timings,"p50_ms":statistics.median(timings),"p95_ms":percentile(timings,.95)}
    dense_result={"synthetic_polygons":100,"synthetic_vertices":100100,"total_features":sum(len(f) for f in dense.data.values()),
                  "total_vertices":sum(load_features(dense.root/d.path,bundled=d.id=="base")[1] for d in dense.project.datasets),
                  "cold_import_seconds":dense_cold,"measurements":dense_measurements}
    package_workspace(root,output/"mediterranean-workspace.zip")
    cpu=platform.processor()
    if not cpu and Path("/proc/cpuinfo").exists():
        cpu=next((x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name")),"unknown")
    result={"platform":platform.platform(),"cpu":cpu,"logical_cpus":os.cpu_count(),"python":platform.python_version(),
            "dependencies":{m:importlib.metadata.version(m) for m in ("aetheratlas","skia-python","shapely","pyproj","pydantic","numpy")},
            "encoder":encoder_version(),"features":feature_count,"vertices":vertex_count,"cold_import_seconds":cold,
            "seed":a.project.settings.seed,"measurements":measurements,"peak_python_process_rss_bytes":memory_bytes(),"videos":proofs,"dense_workload":dense_result}
    (output/"benchmark.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))

if __name__=="__main__":
    main()
