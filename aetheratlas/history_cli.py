"""Historical laboratory CLI; shared validated functions, not a second engine."""
from pathlib import Path
from .project import read_json,MAX_JSON,fail
from .digitize import MAX_SCAN_BYTES,fit_scan
from .history_store import LabStore,migrate_project,export_pack,replay_pack
from .history_demo import create_history_demo,demo_query
from .evidence import EvidenceGraph
from .history_views import export_views

def configure(sub):
    p=sub.add_parser("history",help="local historical evidence laboratory")
    cmds=p.add_subparsers(dest="history_command",required=True)
    for name in ("init","demo","inspect","audit","edit","search","confirm","query","scan-import","fit","digitize","pack","replay","view"):
        s=cmds.add_parser(name)
        s.add_argument("workspace")
        if name=="init":
            s.add_argument("--migrate-v1",action="store_true")
        if name in ("edit","search","confirm","query","digitize","view"):
            s.add_argument("json",type=Path,nargs="?" if name in ("query","view") else None)
        if name in ("edit","confirm","digitize"):
            s.add_argument("--revision",required=True)
        if name=="scan-import":
            s.add_argument("file",type=Path)
            s.add_argument("--id",required=True)
            s.add_argument("--title",required=True)
            s.add_argument("--source",required=True)
            s.add_argument("--rights",required=True)
            s.add_argument("--confirm-rights",action="store_true",required=True)
        if name=="fit":
            s.add_argument("scan")
        if name=="digitize":
            s.add_argument("--snap-pixels",type=float,default=0.)
        if name in ("pack","view"):
            s.add_argument("--out",type=Path,required=True)
        if name=="replay":
            s.add_argument("pack",type=Path)

def result(lab,revision):
    return {"lab":lab.model_dump(mode="json"),"revision":revision}

def execute(args):
    command=args.history_command
    if command=="demo":
        return result(*create_history_demo(args.workspace))
    if command=="replay":
        return replay_pack(args.pack,args.workspace)
    store=LabStore(args.workspace)
    if command=="init":
        return result(*(migrate_project(args.workspace) if args.migrate_v1 else store.init()))
    lab,revision=store.snapshot()
    graph=EvidenceGraph(lab)
    if command=="inspect":
        return result(lab,revision)
    if command=="audit":
        return graph.audit()
    if command=="edit":
        return result(*store.save(read_json(args.json),args.revision))
    if command=="search":
        return graph.gazetteer.search(read_json(args.json))
    if command=="confirm":
        data=read_json(args.json)
        if not isinstance(data,dict) or set(data)!={"query","place_id","alias_id","candidate_sha256","rationale","id"}:
            fail("confirmation JSON requires query, place_id, alias_id, candidate_sha256, rationale and id")
        return result(*store.confirm(**data,expected=args.revision))
    if command=="query":
        return graph.query(read_json(args.json) if args.json else demo_query() if lab.id=="athens-1896-v1" else {})
    if command=="scan-import":
        if args.file.stat().st_size>MAX_SCAN_BYTES:
            fail("original scan byte cap exceeded")
        return result(*store.import_scan(args.file.read_bytes(),id=args.id,title=args.title,source_id=args.source,
                      rights_attestation=args.rights,rights_confirmed=args.confirm_rights,expected=revision))
    if command=="fit":
        if args.scan not in graph.scans:
            fail("unknown scan")
        return fit_scan(graph.scans[args.scan])
    if command=="digitize":
        return result(*store.digitize(read_json(args.json),args.snap_pixels,args.revision))
    if command=="pack":
        return export_pack(args.workspace,args.out)
    if command=="view":
        if args.json is None and lab.id!="athens-1896-v1":
            fail("provide a query JSON with explicit date and geographic extent")
        return export_views(args.workspace,args.out,read_json(args.json) if args.json else demo_query())
    fail("unknown historical command")
