"""Cinematic local authoring, exact stills and long-form composition."""
from pathlib import Path
from .cinematic import Cinema,CinemaStore
from .cinema_demo import create_demo
from .cinema_movie import compose
from .project import read_json,canonical,atomic_write,fail
from .render import render_frame

def configure(sub):
    p=sub.add_parser("cinema",help="local cinematic globe and documentary composer")
    commands=p.add_subparsers(dest="cinema_command",required=True)
    for name in ("demo","init","inspect","edit","frame","movie"):
        s=commands.add_parser(name);s.add_argument("workspace")
        if name=="demo":
            s.add_argument("--seconds",type=int,default=10,help="duration per demo shot")
            s.add_argument("--portrait",action="store_true")
        if name in ("init","edit"):s.add_argument("json",type=Path)
        if name=="edit":s.add_argument("--revision",required=True)
        if name in ("frame","movie"):
            s.add_argument("--profile",choices=["native","low","draft","hd","4k"],default="draft")
            s.add_argument("--out",type=Path,required=True)
        if name=="frame":
            s.add_argument("--frame",type=int,default=0)
            s.add_argument("--format",choices=["png","svg"],default="png")
            s.add_argument("--transparent",action="store_true")
        if name=="movie":
            s.add_argument("--chapter")
            s.add_argument("--shot")
            s.add_argument("--resume",action="store_true")
            s.add_argument("--cache-mib",type=int,default=1024)
def result(film,rev):return {"film":film.model_dump(mode="json"),"revision":rev}
def execute(args):
    cmd=args.cinema_command
    if cmd=="demo":return result(*create_demo(args.workspace,seconds=args.seconds,portrait=args.portrait))
    store=CinemaStore(args.workspace)
    if cmd=="init":return result(*store.save(read_json(args.json)))
    if cmd=="edit":return result(*store.save(read_json(args.json),args.revision))
    if cmd=="inspect":return result(*store.snapshot())
    if cmd=="frame":
        cinema=Cinema(args.workspace)
        d,m=cinema.compile(args.frame,args.profile,transparent=args.transparent)
        sidecar=args.out.with_suffix(args.out.suffix+".json")
        if args.out.exists() or sidecar.exists():fail("cinematic output or metadata already exists")
        atomic_write(args.out,render_frame(d,args.format),overwrite=False)
        atomic_write(sidecar,canonical(m),overwrite=False)
        return {"output":str(args.out),"metadata":m}
    if cmd=="movie":
        import sys
        def progress(done,total):print(f"{done}/{total} verified cinematic frames",file=sys.stderr,flush=True)
        return compose(args.workspace,args.out,args.profile,chapter=args.chapter,shot=args.shot,resume=args.resume,cache_mib=args.cache_mib,progress=progress)
    fail("unknown cinematic command")
