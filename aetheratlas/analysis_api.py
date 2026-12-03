"""Quantitative lab routes on the existing local security boundary."""
from pathlib import Path
from fastapi import Request
from fastapi.responses import HTMLResponse,Response
from .project import fail,canonical
from .workspace import RevisionConflict
from .quantitative import AnalysisStore,report
from .analysis_demo import demo
from .analysis_cli import result
from .analysis_view import display,csv_bytes
from .render import render_frame

STATIC=Path(__file__).parent/"static"

def mount_analysis(app,root,token,decode):
    store=AnalysisStore(root)
    def checked(data,keys):
        if not isinstance(data,dict) or set(data)!=set(keys):fail("invalid analysis request")
        return data
    def snapshot(revision):
        doc,rev=store.snapshot()
        if rev!=revision:raise RevisionConflict("stale analysis revision")
        return doc,rev
    @app.get("/analysis")
    def page():
        return HTMLResponse((STATIC/"analysis.html").read_text(encoding="utf-8").replace("__ATLAS_SESSION__",token))
    @app.get("/analysis.js")
    def script():return Response((STATIC/"analysis.js").read_bytes(),media_type="text/javascript")
    @app.get("/analysis.css")
    def style():return Response((STATIC/"analysis.css").read_bytes(),media_type="text/css")
    @app.get("/api/analysis")
    def get():
        return {"exists":True,**result(*store.snapshot())} if store.exists() else {"exists":False}
    @app.post("/api/analysis/demo")
    async def create(request:Request):
        checked(decode(await request.body()),[])
        return {"exists":True,**result(*store.save(demo()))}
    @app.put("/api/analysis")
    async def save(request:Request):
        data=checked(decode(await request.body()),["document","revision"])
        if not isinstance(data["revision"],str):fail("revision required")
        return result(*store.save(data["document"],data["revision"]))
    @app.post("/api/analysis/query")
    async def query(request:Request):
        data=checked(decode(await request.body()),["query","revision"])
        doc,_=snapshot(data["revision"])
        return report(doc,data["query"])
    @app.post("/api/analysis/figure")
    async def figure(request:Request):
        data=checked(decode(await request.body()),["query","revision","format"])
        fmt=data["format"]
        if fmt not in ("png","svg","csv"):fail("invalid analysis output format")
        doc,_=snapshot(data["revision"]);r=report(doc,data["query"])
        raw=csv_bytes(r["rows"]) if fmt=="csv" else render_frame(display(doc,r),fmt)
        return Response(raw,media_type={"png":"image/png","svg":"image/svg+xml","csv":"text/csv"}[fmt],
                        headers={"Content-Disposition":f'attachment; filename="analysis.{fmt}"'})
