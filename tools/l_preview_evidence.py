"""Measure same-output cold and warm preview operations, not a feature-dropping comparison."""
from pathlib import Path
import json
import math
import platform
import statistics
import time
import os
import importlib.metadata
import cProfile
import pstats
from shapely import get_num_coordinates

from aetheratlas.demo import create_example
from aetheratlas.project import canonical,sha
from aetheratlas.preview_cache import PreviewCache
from aetheratlas.scene import Atlas
from aetheratlas.workspace import Workspace
from aetheratlas.render import render_frame,path_backend
from release_evidence import memory_bytes,percentile


def main():
    out=Path("verification-l")
    out.mkdir(exist_ok=True)
    root=create_example(out/"workspace",seconds=2)
    workspace=Workspace(root)
    features=[]
    for i in range(100):
        cx=-5+(i%10)*2.1
        cy=32+(i//10)*1.6
        ring=[[round(cx+.55*math.cos(2*math.pi*j/1000),9),
               round(cy+.55*math.sin(2*math.pi*j/1000),9)] for j in range(1000)]
        ring.append(ring[0])
        features.append({"type":"Feature","id":f"cell-{i:03d}","properties":{"name":f"Cell {i:03d}"},
                         "geometry":{"type":"Polygon","coordinates":[ring]}})
    _,rev=workspace.snapshot()
    a,rev=workspace.import_geojson(canonical({"type":"FeatureCollection","features":features}),"dense","illustration","illustrative",rev)
    raw=a.project.model_dump(mode="json")
    raw["scenes"][0]["layers"].append({"id":"dense","type":"geometry","dataset":"dense","role":"illustrative","source_ids":["illustration"]})
    a,_=workspace.save(raw,rev)
    frames=[0,5,10,15,20,23]
    result={}
    for profile in ("draft","hd"):
        start=time.perf_counter()
        atlas=Atlas(root)
        load_ms=(time.perf_counter()-start)*1000
        cache=PreviewCache(max_entries=len(frames))
        cold=[]
        warm=[]
        expected={}
        for f in frames:
            start=time.perf_counter()
            entry=cache.get(atlas,f,profile)
            cold.append((time.perf_counter()-start)*1000)
            reference=atlas.compile(f,profile)
            assert entry.png==render_frame(reference.display)
            assert entry.metadata==canonical(reference.metadata)
            expected[f]=(sha(entry.png),json.loads(entry.metadata)["display_sha256"])
        for f in frames:
            start=time.perf_counter()
            entry=cache.get(atlas,f,profile)
            warm.append((time.perf_counter()-start)*1000)
            assert (sha(entry.png),json.loads(entry.metadata)["display_sha256"])==expected[f]
        assert cache.stats()["hits"]==len(frames) and cache.stats()["misses"]==len(frames)
        result[profile]={"load_ms":load_ms,"cold_ms":cold,"warm_ms":warm,
            "cold_p50_ms":statistics.median(cold),"warm_p50_ms":statistics.median(warm),
            "cold_p95_ms":percentile(cold,.95),"warm_p95_ms":percentile(warm,.95),
            "cache":cache.stats(),"frame_hashes":expected}
    # Separate instrumented cold sequential run: do not contaminate latency samples.
    profile_atlas=Atlas(root)
    profiler=cProfile.Profile()
    profiler.enable()
    for frame in frames:
        render_frame(profile_atlas.compile(frame,"draft").display)
    profiler.disable()
    stats=pstats.Stats(profiler)
    hot=[]
    for (filename,line,name),(primitive,calls,self_s,cumulative_s,_) in sorted(stats.stats.items(),key=lambda x:x[1][2],reverse=True)[:30]:
        hot.append({"file":Path(filename).name,"line":line,"function":name,"calls":calls,"self_seconds":self_s,"cumulative_seconds":cumulative_s})
    (out/"cold-profile.json").write_bytes(canonical({"frames":frames,"profile":"draft","top_self_time":hot}))
    print("ATLAS_L_PROFILE "+json.dumps(hot,ensure_ascii=True))
    # Matched fresh-snapshot sequential frames; alternate execution order.
    # No preview cache. Compare every SVG, PNG and canonical metadata byte.
    trials={"reference":[],"array":[]}
    hashes={}
    for repeat in range(3):
        for backend in (("reference","array") if repeat%2==0 else ("array","reference")):
            atlas=Atlas(root)
            timings=[]
            with path_backend(backend):
                for frame in frames:
                    start=time.perf_counter()
                    scene=atlas.compile(frame,"draft")
                    png=render_frame(scene.display)
                    timings.append((time.perf_counter()-start)*1000)
                    identity=(sha(scene.display.svg()),sha(png),sha(canonical(scene.metadata)))
                    if frame in hashes:
                        assert hashes[frame]==identity,(backend,frame)
                    else:
                        hashes[frame]=identity
            trials[backend].append(timings)
    comparison={"frames":frames,"repeats":3,"trials_ms":trials,"hashes":hashes,
        "medians_ms":{k:statistics.median(v for trial in runs for v in trial) for k,runs in trials.items()},
        "p95_ms":{k:percentile([v for trial in runs for v in trial],.95) for k,runs in trials.items()},
        "peak_process_rss_bytes":memory_bytes(),"qualification":"Same-output cold sequential frames; fresh Atlas per trial, alternating backend order, aggregate process peak RSS; no GPU."}
    (out/"serialization-benchmark.json").write_bytes(canonical(comparison))
    print("ATLAS_L_SERIALIZATION "+json.dumps(comparison,ensure_ascii=True))
    report={"schema_version":1,"platform":platform.platform(),"machine":platform.machine(),
        "processor":platform.processor(),"logical_cpus":os.cpu_count(),"python":platform.python_version(),
        "dependencies":{n:importlib.metadata.version(n) for n in ("shapely","pyproj","skia-python","numpy")},
        "features":sum(len(d) for d in a.data.values()),"vertices":sum(int(get_num_coordinates(f.geometry)) for d in a.data.values() for f in d.values()),
        "frame_count":len(frames),"peak_process_rss_bytes":memory_bytes(),"measurements":result,
        "qualification":"Repeat-frame reuse only; same snapshot and profile, byte-identical PNG and scene hashes. Cold includes compile/encode and existing geometry caches; not a claim about sequential movie throughput."}
    (out/"preview-benchmark.json").write_bytes(canonical(report))
    print(json.dumps(report,ensure_ascii=True))


if __name__=="__main__":
    main()
