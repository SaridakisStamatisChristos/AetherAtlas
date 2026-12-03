"""Local-only authoring API, bounded requests, revision isolation and real export jobs."""
from __future__ import annotations

import asyncio
import json
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, Response, JSONResponse
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError

from .geo import inverse_xy
from .project import AtlasError, MAX_JSON, canonical, unique_pairs
from .render import render_frame
from .video import Cancellation,Cancelled,render_video
from .workspace import Workspace,RevisionConflict
from .timeline import edit_project
from .preview_cache import PreviewCache
from .preview_queue import LatestPreview, PreviewSuperseded

STATIC=Path(__file__).parent/"static"


class LocalBoundary:
    def __init__(self,app,hosts,token):
        self.app=app
        self.hosts=hosts
        self.token=token

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        headers={k.decode("latin1").lower():v.decode("latin1") for k,v in scope["headers"]}
        host=headers.get("host","")
        origin=headers.get("origin")
        async def reject(status,detail):
            await JSONResponse({"detail":detail},status_code=status)(scope,receive,send)
        if host not in self.hosts:
            return await reject(403,"Host must be the configured loopback address")
        if origin is not None and origin!="http://"+host:
            return await reject(403,"cross-origin requests are forbidden")
        if scope["method"] not in ("GET","HEAD"):
            if not secrets.compare_digest(headers.get("x-atlas-session","").encode("utf-8"),self.token.encode("ascii")):
                return await reject(403,"invalid local session token")
            # Consume a bounded body even for chunked requests; reject before parsing.
            data=bytearray()
            while True:
                message=await receive()
                if message["type"]=="http.disconnect":
                    return
                data.extend(message.get("body",b""))
                if len(data)>MAX_JSON:
                    return await reject(413,"request exceeds 10 MiB limit")
                if not message.get("more_body",False):
                    break
            consumed=False
            original=receive
            async def receive():
                nonlocal consumed
                if consumed:
                    return await original()
                consumed=True
                return {"type":"http.request","body":bytes(data),"more_body":False}
        async def secure_send(message):
            if message["type"]=="http.response.start":
                message.setdefault("headers",[]).extend([
                    (b"content-security-policy",b"default-src 'self'; img-src 'self' blob:; style-src 'self'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"),
                    (b"x-content-type-options",b"nosniff"),(b"referrer-policy",b"no-referrer"),(b"cache-control",b"no-store")])
            await send(message)
        await self.app(scope,receive,secure_send)


class Jobs:
    def __init__(self):
        self.lock=threading.RLock()
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="atlas-export")
        self.records={}
        self.cancellations={}

    def start(self,atlas,profile,resume,overwrite):
        with self.lock:
            if any(j["state"] in ("queued","running") for j in self.records.values()):
                raise RevisionConflict("one export job at a time")
            while len(self.records)>=32:
                old=next(iter(self.records))
                self.records.pop(old)
                self.cancellations.pop(old,None)
            job=secrets.token_hex(8)
            self.records[job]={"id":job,"state":"queued","completed_frames":0,"total_frames":atlas.project.settings.frames,
                               "profile":profile,"project_sha256":atlas.project_hash,"output":None,"error":None}
            cancel=Cancellation()
            self.cancellations[job]=cancel
            def update(**kw):
                with self.lock:
                    self.records[job].update(kw)
            def run():
                update(state="running")
                try:
                    output,manifest=render_video(atlas,profile,resume=resume,overwrite=overwrite,cancel=cancel,
                                                 progress=lambda done,total:update(completed_frames=done,total_frames=total))
                    update(state="completed",output=str(output.relative_to(atlas.root)),completed_frames=manifest["frames"])
                except Cancelled as exc:
                    update(state="cancelled",error=str(exc))
                except Exception as exc:
                    update(state="failed",error=str(exc))
            self.pool.submit(run)
            return dict(self.records[job])

    def get(self,job):
        with self.lock:
            if job not in self.records:
                raise HTTPException(404,"unknown job")
            return dict(self.records[job])

    def cancel(self,job):
        with self.lock:
            self.get(job)
            self.cancellations[job].cancel()
            return dict(self.records[job])

    def close(self):
        with self.lock:
            for c in self.cancellations.values():
                c.cancel()
        self.pool.shutdown(wait=True,cancel_futures=True)


def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs,
                          parse_constant=lambda value:(_ for _ in ()).throw(AtlasError("nonfinite JSON value")))
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise AtlasError(f"invalid JSON: {exc}") from exc


def create_app(root,port=8765,*,test_host=None):
    store=Workspace(root)
    jobs=Jobs()
    previews=PreviewCache()
    preview_queue=LatestPreview(previews)
    token=secrets.token_urlsafe(32)
    hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
    if test_host:
        hosts.add(test_host)
    app=FastAPI(title="AetherAtlas local studio",docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(LocalBoundary,hosts=hosts,token=token)
    app.state.session=token
    app.state.workspace=store
    app.state.jobs=jobs
    app.state.previews=previews
    app.state.preview_queue=preview_queue

    @app.on_event("shutdown")
    def shutdown():
        preview_queue.close()
        jobs.close()
        previews.clear()

    @app.exception_handler(AtlasError)
    def invalid(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=409 if isinstance(exc,RevisionConflict) else 422)

    @app.exception_handler(ValidationError)
    def invalid_model(request,exc):
        return JSONResponse({"detail":str(exc)},status_code=422)

    @app.exception_handler(OSError)
    def io_error(request,exc):
        return JSONResponse({"detail":f"local I/O error: {exc}"},status_code=500)

    @app.get("/")
    def index():
        return HTMLResponse((STATIC/"index.html").read_text(encoding="utf-8").replace("__ATLAS_SESSION__",token))

    @app.get("/app.js")
    def script():
        return Response((STATIC/"app.js").read_bytes(),media_type="text/javascript")

    @app.get("/style.css")
    def style():
        return Response((STATIC/"style.css").read_bytes(),media_type="text/css")

    def snapshot(revision=None):
        # A cache hit must not trust timestamps alone (especially on Windows).
        atlas,rev=store.snapshot(verify_content=True)
        if revision is not None and revision!=rev:
            raise RevisionConflict("stale preview revision")
        return atlas,rev

    def payload(atlas,rev):
        return {"project":atlas.project.model_dump(mode="json"),"revision":rev,"project_sha256":atlas.project_hash,
                "geometry_repairs":atlas.repairs}

    @app.get("/api/project")
    def get_project():
        return payload(*snapshot())

    @app.put("/api/project")
    async def save(request:Request):
        data=decode(await request.body())
        if not isinstance(data,dict) or set(data)!={"project","revision"}:
            raise AtlasError("expected project and revision")
        return payload(*store.save(data["project"],data["revision"]))

    @app.post("/api/timeline")
    async def timeline(request:Request):
        data=decode(await request.body())
        if not isinstance(data,dict) or set(data)!={"command","revision"}:
            raise AtlasError("expected timeline command and revision")
        atlas,rev=snapshot(data["revision"])
        edited=edit_project(atlas.project,data["command"])
        return payload(*store.save(edited.model_dump(mode="json"),rev))

    @app.post("/api/parse")
    async def parse_editor(request:Request):
        data=decode(await request.body())
        if not isinstance(data,dict) or set(data)!={"text"} or not isinstance(data["text"],str):
            raise AtlasError("expected raw JSON text")
        try:
            raw=data["text"].encode("utf-8")
        except UnicodeError:
            raise AtlasError("invalid Unicode in raw editor")
        return {"value":decode(raw)}

    @app.post("/api/captions")
    async def import_subtitles(request:Request):
        data=decode(await request.body())
        if not isinstance(data,dict) or set(data)!={"srt","source","revision","replace"} or not isinstance(data["srt"],str):
            raise AtlasError("invalid caption import")
        try:
            raw=data["srt"].encode("utf-8")
        except UnicodeError:
            raise AtlasError("invalid caption Unicode")
        return payload(*store.import_srt(raw,data["source"],data["revision"],replace=data["replace"]))

    @app.post("/api/import")
    async def import_data(request:Request):
        data=decode(await request.body())
        if not isinstance(data,dict) or set(data)!={"geojson","id","source","role","revision"} or not isinstance(data.get("geojson"),str):
            raise AtlasError("invalid import request")
        return payload(*store.import_geojson(data["geojson"].encode("utf-8"),data["id"],data["source"],data["role"],data["revision"]))

    @app.get("/api/preview")
    async def preview(request:Request,frame:int,revision:str,profile:str="draft"):
        if profile!="draft":
            raise AtlasError("interactive preview only supports draft profile")
        atlas,rev=await run_in_threadpool(snapshot,revision)
        if not 0<=frame<atlas.project.settings.frames:
            raise AtlasError("frame outside project")
        work=preview_queue.submit(atlas,frame,profile)
        future=asyncio.wrap_future(work.future)
        try:
            while not future.done():
                await asyncio.wait((future,),timeout=.05)
                if not future.done() and await request.is_disconnected():
                    preview_queue.cancel(work)
                    break
            entry=await future
        except PreviewSuperseded as exc:
            raise RevisionConflict(str(exc)) from exc
        except asyncio.CancelledError:
            preview_queue.cancel(work)
            raise
        await run_in_threadpool(snapshot,rev)
        return Response(entry.png,media_type="image/png",headers={"X-Atlas-Revision":rev})

    @app.get("/api/inspect")
    def inspect(frame:int,revision:str):
        atlas,rev=snapshot(revision)
        metadata=previews.inspect(atlas,frame,"draft")
        snapshot(rev)
        return Response(metadata,media_type="application/json")

    @app.get("/api/pick")
    def pick(frame:int,revision:str,x:float,y:float):
        atlas,_=snapshot(revision)
        return atlas.compile(frame,"draft").hit(x,y)

    @app.get("/api/pan")
    def pan(frame:int,revision:str,dx:float,dy:float):
        import math
        if not math.isfinite(dx) or not math.isfinite(dy) or abs(dx)>2000 or abs(dy)>2000:
            raise AtlasError("pan outside bounds")
        atlas,_=snapshot(revision)
        compiled=atlas.compile(frame,"draft")
        cam=compiled.camera
        x=(cam.left+cam.right)/2-dx
        y=(cam.top+cam.bottom)/2-dy
        lon,lat=inverse_xy(*cam.inverse(x,y),compiled.projection,compiled.meridian)
        lon=(lon-compiled.meridian+180)%360-180+compiled.meridian
        return {"lon":lon,"lat":lat}

    @app.get("/api/still")
    def still(frame:int,revision:str,format:str="png"):
        atlas,_=snapshot(revision)
        if format not in ("png","svg"):
            raise AtlasError("invalid still format")
        compiled=atlas.compile(frame)
        media="image/png" if format=="png" else "image/svg+xml"
        return Response(render_frame(compiled.display,format),media_type=media,
                        headers={"Content-Disposition":f'attachment; filename="atlas-frame-{frame}.{format}"'})

    @app.post("/api/export")
    async def export(request:Request):
        data=decode(await request.body())
        if not isinstance(data,dict) or set(data)!={"revision","profile","resume","overwrite"}:
            raise AtlasError("invalid export request")
        if data["profile"] not in ("native","low","draft","hd") or type(data["resume"]) is not bool or type(data["overwrite"]) is not bool:
            raise AtlasError("invalid export parameters")
        atlas,_=snapshot(data["revision"])
        return jobs.start(atlas,data["profile"],data["resume"],data["overwrite"])

    @app.get("/api/jobs/{job}")
    def job_status(job:str):
        return jobs.get(job)

    @app.post("/api/jobs/{job}/cancel")
    def cancel_job(job:str):
        return jobs.cancel(job)

    from .history_api import mount_history
    mount_history(app,store.root,token,decode)
    from .analysis_api import mount_analysis
    mount_analysis(app,store.root,token,decode)
    from .cinema_api import mount_cinema
    mount_cinema(app,store.root,token,decode)
    return app
