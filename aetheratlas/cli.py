"""Command-line entrypoint: the same core used by the local studio."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import sys
from pathlib import Path

from pydantic import ValidationError

from .demo import EXAMPLES,create_example
from .project import AtlasError, atomic_write, canonical, check_assets, fail
from .render import render_frame
from .scene import Atlas
from .video import Cancelled,MissingTool,encoder_version,render_video,purge_cache
from .workspace import Workspace,package_workspace


def emit(value):
    # Redirected Windows stdout may use a legacy code page, even under -I.
    # Preflight the complete JSON before writing any bytes: if Unicode is not
    # representable, escape it losslessly instead of failing after publication.
    payload=json.dumps(value,ensure_ascii=False,indent=2,default=str)
    encoding=getattr(sys.stdout,"encoding",None)
    if encoding:
        try:
            payload.encode(encoding,errors="strict")
        except UnicodeEncodeError:
            payload=json.dumps(value,ensure_ascii=True,indent=2,default=str)
    print(payload)


def parser():
    p=argparse.ArgumentParser(prog="aetheratlas",description="Offline cinematic geographic atlas studio")
    p.add_argument("--debug",action="store_true")
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("doctor",help="verify runtime assets, Python, dependencies and FFmpeg")
    new=sub.add_parser("new",help="create an editable example workspace")
    new.add_argument("workspace")
    new.add_argument("--template",choices=EXAMPLES,default="mediterranean-passages")
    ex=sub.add_parser("examples")
    ex.add_argument("action",choices=["list"])
    cache=sub.add_parser("cache",help="explicit generated video cache maintenance")
    cache.add_argument("action",choices=["purge"])
    cache.add_argument("workspace")
    from .history_cli import configure as configure_history
    configure_history(sub)
    from .analysis_cli import configure as configure_analysis
    configure_analysis(sub)
    from .cinema_cli import configure as configure_cinema
    configure_cinema(sub)
    from .exchange_cli import configure as configure_exchange
    configure_exchange(sub)
    from .script_plan import configure as configure_script
    configure_script(sub)
    from .local_narration import configure as configure_narration
    configure_narration(sub)
    from .extensions import configure as configure_extensions
    configure_extensions(sub)
    from .render_jobs import configure as configure_jobs
    configure_jobs(sub)
    from .gpu_globe import configure as configure_gpu_globe
    configure_gpu_globe(sub)
    printing=sub.add_parser("print",help="physical-size multi-page PDF/SVG map atlas")
    printing.add_argument("workspace")
    printing.add_argument("--out",type=Path,required=True)
    printing.add_argument("--plan",type=Path,help="validated print plan JSON; defaults to each scene start")
    terrain=sub.add_parser("terrain",help="offline GeoTIFF terrain and bathymetry")
    ts=terrain.add_subparsers(dest="terrain_command",required=True)
    tp=ts.add_parser("prepare")
    tp.add_argument("source",type=Path)
    tp.add_argument("destination",type=Path)
    tp.add_argument("--license",required=True)
    tp.add_argument("--locator",required=True)
    tp.add_argument("--datum",required=True)
    tp.add_argument("--unit",choices=["m","ft"],default="m")
    tp.add_argument("--kind",choices=["elevation","bathymetry"],default="elevation")
    tp.add_argument("--positive-down",action="store_true")
    tv=ts.add_parser("verify")
    tv.add_argument("root",type=Path)
    tr=ts.add_parser("render")
    tr.add_argument("root",type=Path)
    tr.add_argument("--out",type=Path,required=True)
    tr.add_argument("--epsg",type=int,required=True)
    tr.add_argument("--bounds",type=float,nargs=4,required=True)
    tr.add_argument("--width",type=int,default=960)
    tr.add_argument("--height",type=int,default=540)
    tr.add_argument("--resampling",choices=["nearest","bilinear"],default="bilinear")
    tr.add_argument("--azimuth",type=float,default=315.)
    tr.add_argument("--elevation",type=float,default=45.)
    tr.add_argument("--no-shade",action="store_true")
    tr.add_argument("--contours",type=float,nargs="*",default=[])
    pack=sub.add_parser("pack",help="prepare, verify and install pinned local Natural Earth data")
    ps=pack.add_subparsers(dest="pack_command",required=True)
    ps.add_parser("list")
    prep=ps.add_parser("prepare")
    prep.add_argument("source",type=Path)
    prep.add_argument("destination",type=Path)
    prep.add_argument("names",nargs="+")
    pv=ps.add_parser("verify")
    pv.add_argument("root",type=Path)
    pi=ps.add_parser("install")
    pi.add_argument("root",type=Path)
    pi.add_argument("workspace")
    pi.add_argument("name")
    pi.add_argument("--scene",default="opening")
    data=sub.add_parser("data")
    ds=data.add_subparsers(dest="data_command",required=True)
    li=ds.add_parser("list")
    li.add_argument("workspace",nargs="?")
    imp=ds.add_parser("import")
    imp.add_argument("workspace")
    imp.add_argument("file",type=Path)
    imp.add_argument("--id",required=True)
    imp.add_argument("--source",required=True)
    imp.add_argument("--role",choices=["modern-basemap","historical","illustrative","thematic"],default="illustrative")
    topo=ds.add_parser("topojson")
    topo.add_argument("workspace")
    topo.add_argument("file",type=Path)
    topo.add_argument("--object",required=True)
    topo.add_argument("--id",required=True)
    topo.add_argument("--source",required=True)
    topo.add_argument("--role",choices=["modern-basemap","historical","illustrative","thematic"],default="illustrative")
    srt=ds.add_parser("srt",help="import local UTF-8 captions mapped to film frames")
    srt.add_argument("workspace")
    srt.add_argument("file",type=Path)
    srt.add_argument("--source",required=True)
    srt.add_argument("--replace",action="store_true")
    csv=ds.add_parser("csv")
    csv.add_argument("workspace")
    csv.add_argument("file",type=Path)
    csv.add_argument("--scene",required=True)
    csv.add_argument("--layer",required=True)
    csv.add_argument("--id-column",default="id")
    csv.add_argument("--value-column",default="value")
    csv.add_argument("--source",required=True)
    for name in ("validate","render","inspect","preview","video","package"):
        a=sub.add_parser(name)
        a.add_argument("workspace")
        if name in ("render","inspect"):
            a.add_argument("--frame",type=int,default=0)
            a.add_argument("--lod-pixels",type=float,default=0.,help="explicit bounded cartographic detail reduction (0–2 pixels)")
            a.add_argument("--profile",choices=["native","low","draft","hd"],default="native")
        if name=="render":
            a.add_argument("--format",choices=["png","svg"],default="png")
            a.add_argument("--out",type=Path,required=True)
            a.add_argument("--overwrite",action="store_true")
            a.add_argument("--transparent",action="store_true",help="omit paper/sea background for compositing")
        if name=="inspect":
            a.add_argument("--json",action="store_true")
        if name=="validate":
            a.add_argument("--strict",action="store_true")
        if name=="preview":
            a.add_argument("--port",type=int,default=8765)
        if name=="video":
            a.add_argument("--profile",choices=["native","low","draft","hd"],default="draft")
            a.add_argument("--workers",type=int,default=1)
            a.add_argument("--cache-mib",type=int,default=512)
            a.add_argument("--resume",action="store_true")
            a.add_argument("--overwrite",action="store_true")
        if name=="package":
            a.add_argument("--out",type=Path,required=True)
    return p


def execute(args):
    cmd=args.command
    if cmd=="doctor":
        import skia,shapely,pyproj
        from .render import font_supported
        from .geo import project_xy
        report={"python":platform.python_version(),"platform":platform.platform(),
                "dependencies":{m:importlib.metadata.version(m) for m in ("aetheratlas","skia-python","shapely","pyproj","pydantic","fonttools")},
                "assets":check_assets(),"greek_glyphs":font_supported("Αθήνα","sans") and font_supported("Αθήνα","serif"),
                "projection_sample":project_xy(1,0,"mercator"),"ffmpeg":encoder_version(),"cwd_writable":os.access(Path.cwd(),os.W_OK)}
        emit(report)
    elif cmd=="new":
        print(create_example(args.workspace,args.template))
    elif cmd=="examples":
        emit({name:{"title":v[0],"theme":v[1],"seconds":v[2],"portrait":v[3]} for name,v in EXAMPLES.items()})
    elif cmd=="cache":
        emit({"purged_bytes":purge_cache(args.workspace)})
    elif cmd=="narration":
        from .local_narration import execute as execute_narration
        emit(execute_narration(args))
    elif cmd=="script":
        from .script_plan import execute as execute_script
        emit(execute_script(args))
    elif cmd=="exchange":
        from .exchange_cli import execute as execute_exchange
        emit(execute_exchange(args))
    elif cmd=="cinema":
        from .cinema_cli import execute as execute_cinema
        emit(execute_cinema(args))
    elif cmd=="analysis":
        from .analysis_cli import execute as execute_analysis
        emit(execute_analysis(args))
    elif cmd=="history":
        from .history_cli import execute as execute_history
        emit(execute_history(args))
    elif cmd=="extension":
        from .extensions import execute as execute_extension
        emit(execute_extension(args))
    elif cmd=="render-job":
        from .render_jobs import execute as execute_jobs
        emit(execute_jobs(args))
    elif cmd=="gpu-globe":
        from .gpu_globe import execute as execute_gpu_globe
        emit(execute_gpu_globe(args))
    elif cmd=="print":
        from .print_atlas import export,PrintPlan
        from .project import read_json
        plan=PrintPlan.model_validate(read_json(args.plan)) if args.plan else None
        emit(export(args.workspace,args.out,plan))
    elif cmd=="terrain":
        from .terrain import prepare,verify,render
        if args.terrain_command=="prepare":
            emit(prepare(args.source,args.destination,license=args.license,locator=args.locator,datum=args.datum,unit=args.unit,kind=args.kind,positive_down=args.positive_down))
        elif args.terrain_command=="verify":
            emit(verify(args.root))
        else:
            emit(render(args.root,args.out,epsg=args.epsg,bounds=args.bounds,width=args.width,height=args.height,resampling=args.resampling,azimuth=args.azimuth,elevation=args.elevation,shade=not args.no_shade,levels=args.contours))
    elif cmd=="pack":
        from .packs import CATALOG,prepare,verify,install
        if args.pack_command=="list":
            emit(CATALOG)
        elif args.pack_command=="prepare":
            emit(prepare(args.source,args.destination,args.names))
        elif args.pack_command=="verify":
            emit(verify(args.root))
        else:
            a,rev=install(args.root,args.workspace,args.name,args.scene)
            emit({"revision":rev,"project":a.project.id})
    elif cmd=="data":
        if args.data_command=="list":
            if args.workspace:
                a=Atlas(args.workspace)
                emit([d.model_dump(mode="json") for d in a.project.datasets])
            else:
                emit(check_assets())
        else:
            from .project import MAX_DATA,MAX_JSON
            cap=MAX_DATA if args.data_command in ("import","topojson") else MAX_JSON
            if args.file.stat().st_size>cap:
                fail("input file exceeds byte limit")
            store=Workspace(args.workspace)
            _,rev=store.snapshot()
            if args.data_command=="import":
                a,rev=store.import_geojson(args.file.read_bytes(),args.id,args.source,args.role,rev)
            elif args.data_command=="topojson":
                from .topojson import decode_topology
                from .project import read_json
                a,rev=store.import_geojson(canonical(decode_topology(read_json(args.file,MAX_DATA),args.object)),args.id,args.source,args.role,rev)
            elif args.data_command=="srt":
                a,rev=store.import_srt(args.file.read_bytes(),args.source,rev,replace=args.replace)
            else:
                a,rev=store.import_csv(args.file.read_bytes(),args.scene,args.layer,args.id_column,args.value_column,args.source,rev)
            emit({"revision":rev,"project":a.project.id})
    elif cmd=="validate":
        a=Atlas(args.workspace)
        evidence=[]
        for scene in a.project.scenes:
            frames={scene.start_frame,scene.end_frame-1}
            if args.strict:
                for track in scene.tracks:
                    frames.update(k.frame for k in track.keys)
                    frames.update((x.frame+y.frame)//2 for x,y in zip(track.keys,track.keys[1:]))
            for frame in sorted(frames):
                s=a.compile(frame,"draft")
                evidence.append(s.metadata)
        emit({"valid":True,"project_sha256":a.project_hash,"geometry_repairs":a.repairs,"frames_checked":evidence})
    elif cmd in ("render","inspect"):
        a=Atlas(args.workspace)
        s=a.compile(args.frame,args.profile,transparent=getattr(args,"transparent",False),lod_pixels=args.lod_pixels)
        if cmd=="inspect":
            emit(s.metadata)
        else:
            atomic_write(args.out,render_frame(s.display,args.format),overwrite=args.overwrite)
            sidecar=args.out.with_suffix(args.out.suffix+".json")
            atomic_write(sidecar,canonical(s.metadata),overwrite=args.overwrite)
            emit({"output":str(args.out),"metadata":str(sidecar),**s.metadata})
    elif cmd=="video":
        def report(done,total):
            if done==total or done%24==0:
                print(f"{done}/{total} frames verified in completed chunks",file=sys.stderr,flush=True)
        out,manifest=render_video(args.workspace,args.profile,workers=args.workers,resume=args.resume,overwrite=args.overwrite,progress=report,cache_mib=args.cache_mib)
        emit({"output":str(out),"segment":manifest})
    elif cmd=="package":
        print(package_workspace(args.workspace,args.out))
    elif cmd=="preview":
        import uvicorn
        from .studio import create_app
        if not 1024<=args.port<=65535:
            fail("port outside permitted local range")
        uvicorn.run(create_app(args.workspace,args.port),host="127.0.0.1",port=args.port)


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        execute(args)
        return 0
    except (KeyboardInterrupt,Cancelled):
        print("Interrupted",file=sys.stderr)
        return 130
    except (MissingTool,ImportError,FileNotFoundError) as exc:
        if args.debug:
            raise
        print(f"Dependency/data: {exc}",file=sys.stderr)
        return 3
    except (AtlasError,ValidationError,ValueError) as exc:
        if args.debug:
            raise
        print(f"Validation: {exc}",file=sys.stderr)
        return 2
    except (OSError,RuntimeError) as exc:
        if args.debug:
            raise
        print(f"I/O or rendering failure: {exc}",file=sys.stderr)
        return 4


if __name__=="__main__":
    raise SystemExit(main())
