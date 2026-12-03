"""Local quantitative workspace CLI."""
from pathlib import Path
from .project import read_json,fail
from .quantitative import AnalysisStore,report
from .analysis_demo import create_analysis_demo
from .analysis_view import export

def configure(sub):
    p=sub.add_parser("analysis",help="local quantitative geographic laboratory")
    cmds=p.add_subparsers(dest="analysis_command",required=True)
    for name in ("demo","init","inspect","edit","query","view"):
        s=cmds.add_parser(name);s.add_argument("workspace")
        if name in ("init","edit"):s.add_argument("json",type=Path)
        if name=="edit":s.add_argument("--revision",required=True)
        if name in ("query","view"):s.add_argument("--query",type=Path)
        if name=="view":s.add_argument("--out",type=Path,required=True)
def result(doc,rev):
    return {"document":doc.model_dump(mode="json"),"revision":rev}
def execute(args):
    cmd=args.analysis_command
    if cmd=="demo":return result(*create_analysis_demo(args.workspace))
    store=AnalysisStore(args.workspace)
    if cmd=="init":return result(*store.save(read_json(args.json)))
    if cmd=="edit":return result(*store.save(read_json(args.json),args.revision))
    doc,rev=store.snapshot()
    if cmd=="inspect":return result(doc,rev)
    query=read_json(args.query) if args.query else {}
    if cmd=="query":return report(doc,query)
    if cmd=="view":return export(doc,query,args.out)
    fail("unknown analysis command")
