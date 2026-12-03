"""Cinematic local studio on the existing loopback/token boundary."""
from pathlib import Path
from fastapi import Request
from fastapi.responses import HTMLResponse,Response
from .project import fail,canonical
from .workspace import RevisionConflict
from .cinematic import Cinema,CinemaStore
from .cinema_cli import result
from .render import render_frame

STATIC=Path(__file__).parent/"static"

def mount_cinema(app,root,token,decode):
    store=CinemaStore(root)
    def checked(data,keys):
        if not isinstance(data,dict) or set(data)!=set(keys):fail("invalid cinema request")
        return data
    @app.get("/cinema")
    def page():return HTMLResponse((STATIC/"cinema.html").read_text(encoding="utf-8").replace("__ATLAS_SESSION__",token))
    @app.get("/cinema.js")
    def script():return Response((STATIC/"cinema.js").read_bytes(),media_type="text/javascript")
    @app.get("/cinema.css")
    def css():return Response((STATIC/"cinema.css").read_bytes(),media_type="text/css")
    @app.get("/api/cinema")
    def get():
        return {"exists":True,**result(*store.snapshot())} if store.exists() else {"exists":False}
    @app.put("/api/cinema")
    async def save(request:Request):
        data=checked(decode(await request.body()),["film","revision"])
        if not isinstance(data["revision"],str):fail("revision required")
        return result(*store.save(data["film"],data["revision"]))
    @app.post("/api/cinema/init")
    async def init(request:Request):
        data=checked(decode(await request.body()),["film"])
        return result(*store.save(data["film"]))
    @app.post("/api/cinema/frame")
    async def frame(request:Request):
        data=checked(decode(await request.body()),["revision","frame","profile","format","transparent"])
        film,rev=store.snapshot()
        if rev!=data["revision"]:raise RevisionConflict("stale cinematic revision")
        if type(data["frame"]) is not int or type(data["transparent"]) is not bool or data["profile"] not in ("low","draft","hd") or data["format"] not in ("png","svg","json"):
            fail("unsupported browser frame request; use CLI for 4K/native")
        d,m=Cinema(root,film).compile(data["frame"],data["profile"],transparent=data["transparent"])
        fmt=data["format"]
        return Response(canonical(m) if fmt=="json" else render_frame(d,fmt),media_type={"json":"application/json","png":"image/png","svg":"image/svg+xml"}[fmt],
                        headers={"Content-Disposition":f'attachment; filename="cinema-{data["frame"]:06d}.{fmt}"'})
