"""Research endpoints mounted on the existing local studio security boundary."""
from pathlib import Path
from tempfile import TemporaryDirectory
import base64
import binascii
from fastapi import Request
from fastapi.responses import HTMLResponse,Response
from .project import fail,canonical
from .workspace import RevisionConflict
from .history_store import LabStore,migrate_project
from .history_cli import result
from .evidence import EvidenceGraph
from .digitize import fit_scan
from .history_views import export_views

STATIC=Path(__file__).parent/"static"

def mount_history(app,root,token,decode):
    store=LabStore(root)
    def checked(data,keys):
        if not isinstance(data,dict) or set(data)!=set(keys):
            fail("invalid historical research request")
        return data
    def snapshot(revision):
        lab,rev=store.snapshot()
        if rev!=revision:
            raise RevisionConflict("stale historical lab revision")
        return lab,rev

    @app.get("/history")
    def history_page():
        return HTMLResponse((STATIC/"history.html").read_text(encoding="utf-8").replace("__ATLAS_SESSION__",token))

    @app.get("/history.js")
    def history_script():
        return Response((STATIC/"history.js").read_bytes(),media_type="text/javascript")

    @app.get("/history.css")
    def history_style():
        return Response((STATIC/"history.css").read_bytes(),media_type="text/css")

    @app.get("/api/history")
    def get_lab():
        if not store.exists():
            return {"exists":False}
        return {"exists":True,**result(*store.snapshot())}

    @app.post("/api/history/init")
    async def init_lab(request:Request):
        data=checked(decode(await request.body()),["migrate"])
        if type(data["migrate"]) is not bool:
            fail("migrate must be boolean")
        with store.lock:
            lab,rev=migrate_project(root) if data["migrate"] else store.init()
        return {"exists":True,**result(lab,rev)}

    @app.put("/api/history")
    async def save_lab(request:Request):
        data=checked(decode(await request.body()),["lab","revision"])
        return result(*store.save(data["lab"],data["revision"]))

    @app.post("/api/history/search")
    async def search(request:Request):
        data=checked(decode(await request.body()),["query","revision"])
        lab,_=snapshot(data["revision"])
        return EvidenceGraph(lab).gazetteer.search(data["query"])

    @app.post("/api/history/confirm")
    async def confirm(request:Request):
        data=checked(decode(await request.body()),["query","place_id","alias_id","candidate_sha256","rationale","id","revision"])
        return result(*store.confirm(data["query"],data["place_id"],data["alias_id"],data["candidate_sha256"],
                                    data["rationale"],data["id"],data["revision"]))

    @app.post("/api/history/query")
    async def query(request:Request):
        data=checked(decode(await request.body()),["query","revision"])
        lab,_=snapshot(data["revision"])
        report=EvidenceGraph(lab).query(data["query"])
        # Bound response expansion from claim/source joins.
        if len(canonical(report))>32*1024*1024:
            fail("query result exceeds 32 MiB; narrow dates, region or views")
        return report

    @app.get("/api/history/audit")
    def audit(revision:str):
        lab,_=snapshot(revision)
        return EvidenceGraph(lab).audit()

    @app.post("/api/history/scan")
    async def import_scan(request:Request):
        data=checked(decode(await request.body()),["base64","id","title","source_id","rights_attestation","rights_confirmed","revision"])
        if not isinstance(data["base64"],str) or len(data["base64"])>8*1024*1024 or data["rights_confirmed"] is not True:
            fail("browser scan limit 6 MiB; explicit rights confirmation required; use CLI for larger scans")
        try:
            raw=base64.b64decode(data["base64"],validate=True)
        except (ValueError,binascii.Error):
            fail("invalid scan base64")
        return result(*store.import_scan(raw,id=data["id"],title=data["title"],source_id=data["source_id"],
                                        rights_attestation=data["rights_attestation"],rights_confirmed=data["rights_confirmed"],expected=data["revision"]))

    @app.get("/api/history/scan/{id}")
    def scan(id:str,revision:str):
        with store.lock:
            snapshot(revision)
            return Response(store.preview(id),media_type="image/png")

    @app.post("/api/history/fit")
    async def fit(request:Request):
        data=checked(decode(await request.body()),["id","revision"])
        lab,_=snapshot(data["revision"])
        s=next((x for x in lab.scans if x.id==data["id"]),None)
        if s is None:
            fail("unknown scan")
        return fit_scan(s)

    @app.post("/api/history/digitize")
    async def digitize(request:Request):
        data=checked(decode(await request.body()),["region","snap_pixels","revision"])
        if type(data["snap_pixels"]) not in (int,float):
            fail("snap_pixels must be numeric")
        return result(*store.digitize(data["region"],data["snap_pixels"],data["revision"]))

    @app.post("/api/history/view")
    async def view(request:Request):
        data=checked(decode(await request.body()),["query","revision","format"])
        if data["format"] not in ("png","svg"):
            fail("invalid historical view format")
        with store.lock:
            snapshot(data["revision"])
            with TemporaryDirectory(prefix="atlas-history-view-") as temp:
                out=Path(temp)/"comparison"
                export_views(root,out,data["query"])
                snapshot(data["revision"])
                fmt=data["format"]
                return Response((out/("comparison."+fmt)).read_bytes(),media_type="image/png" if fmt=="png" else "image/svg+xml",
                                headers={"Content-Disposition":f'attachment; filename="history-comparison.{fmt}"'})
