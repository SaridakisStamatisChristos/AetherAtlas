"""Measure real local dense frame jobs and create a reviewable contact sheet."""
from pathlib import Path
import json
import os
import platform
import statistics
import time

from PIL import Image,ImageDraw
from shapely import get_num_coordinates
from aetheratlas.project import canonical,sha
from aetheratlas.render_jobs import prepare,run,verify,peak_rss_bytes
from aetheratlas.workspace import Workspace
from aetheratlas.preview_cache import PreviewCache
from aetheratlas.scene import Atlas


def main():
    out=Path("verification-l").resolve()
    root=out/"workspace"
    workspace=Workspace(root)
    atlas,_=workspace.snapshot(verify_content=True)
    cache=PreviewCache()
    expected=cache.get(atlas,0)
    check_ms=[]
    combined_ms=[]
    for _ in range(10):
        start=time.perf_counter()
        snapshot,_=workspace.snapshot(verify_content=True)
        check_ms.append((time.perf_counter()-start)*1000)
        start=time.perf_counter()
        snapshot,_=workspace.snapshot(verify_content=True)
        actual=cache.get(snapshot,0)
        combined_ms.append((time.perf_counter()-start)*1000)
        assert actual==expected
    n=min(24,atlas.project.settings.frames)
    runs=[]
    identity=None
    for workers in (1,2,4):
        job=out/f"capacity-{workers}"
        start=time.perf_counter()
        prepared=prepare(root,job,profile="draft",start=0,end=n)
        prepare_s=time.perf_counter()-start
        digest=prepared["job_sha256"]
        start=time.perf_counter()
        result=run(job,digest,workers=workers)
        wall_s=time.perf_counter()-start
        verified=verify(job,digest)
        assert verified["frame_count"]==n
        assert verified["frame_set_sha256"]==result["frame_set_sha256"]
        if identity is None:
            identity=result["frame_set_sha256"]
        assert result["frame_set_sha256"]==identity
        assert sum(r["rendered"] for r in result["ranges"])==n
        reused=run(job,digest,workers=workers)
        assert sum(r["reused"] for r in reused["ranges"])==n
        runs.append({"workers":workers,"prepare_seconds":prepare_s,"wall_seconds":wall_s,
            "frames_per_second":n/wall_s,"frame_set_sha256":identity,
            "output_bytes":sum(p.stat().st_size for p in (job/"frames").iterdir()),
            "snapshot_bytes":sum(p.stat().st_size for p in (job/"snapshot").rglob("*") if p.is_file()),
            "worker_ranges":result["ranges"],"resume_seconds":reused["elapsed_seconds"],
            "parent_peak_rss_bytes":peak_rss_bytes()})
    sheet=Image.new("RGB",(960,600),"#202a35")
    draw=ImageDraw.Draw(sheet)
    for i,frame in enumerate((0,4,8,12,16,23)):
        path=out/"capacity-4"/"frames"/f"{min(frame,n-1):08d}.png"
        with Image.open(path) as image:
            image=image.convert("RGB")
            image.thumbnail((312,252))
            x=(i%3)*320+4;y=(i//3)*300+8
            sheet.paste(image,(x,y))
            draw.text((x,y+image.height+8),f"Frame {min(frame,n-1)}",fill="white")
    sheet.save(out/"capacity-contact-sheet.png")
    report={"schema_version":1,"platform":platform.platform(),"logical_cpus":os.cpu_count(),
            "features":sum(len(d) for d in atlas.data.values()),
            "vertices":sum(int(get_num_coordinates(f.geometry)) for d in atlas.data.values() for f in d.values()),
            "frames":n,"runs":runs,"content_check_ms":check_ms,"validated_cache_ms":combined_ms,
            "content_check_p50_ms":statistics.median(check_ms),
            "validated_cache_p50_ms":statistics.median(combined_ms),
            "contact_sheet_sha256":sha((out/"capacity-contact-sheet.png").read_bytes()),
            "qualification":"Measured local workload only. Worker peak RSS is per process and is not simultaneous aggregate RSS. No remote, GPU or generalized throughput claim."}
    (out/"capacity-evidence.json").write_bytes(canonical(report))
    print("ATLAS_L_CAPACITY "+json.dumps(report,ensure_ascii=True))


if __name__=="__main__":
    main()
