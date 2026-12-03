"""CPU H.264 chunks, exact frame verification, resume and portable segment manifests."""
from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path

from .project import AtlasError, atomic_write, canonical, fail, file_sha, local_path, read_json, sha
from .render import render_frame
from .scene import Atlas

CHUNK_SECONDS=5
DEFAULT_CACHE_MIB=512


class MissingTool(AtlasError):
    pass


class Cancelled(AtlasError):
    pass


def executable(name):
    result=shutil.which(name)
    if not result:
        raise MissingTool(f"{name} not found on PATH; install FFmpeg with libx264")
    return result


def command(args,*,cwd=None,timeout=300):
    result=subprocess.run(args,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False)
    if result.returncode:
        raise AtlasError(f"{Path(args[0]).name} failed: {result.stderr.decode('utf-8',errors='replace')[-3000:]}")
    return result.stdout


def encoder_version():
    ffmpeg=executable("ffmpeg")
    ffprobe=executable("ffprobe")
    version=command([ffmpeg,"-version"],timeout=20).decode().splitlines()[0]
    encoders=command([ffmpeg,"-hide_banner","-encoders"],timeout=20).decode()
    if "libx264" not in encoders:
        raise MissingTool("FFmpeg libx264 encoder is not available")
    command([ffprobe,"-version"],timeout=20)
    return version


def probe(path):
    raw=command([executable("ffprobe"),"-v","error","-protocol_whitelist","file,pipe","-f","mov","-count_frames","-show_streams","-show_format","-of","json",str(path)],timeout=120)
    return json.loads(raw)


def checked_video(path,width,height,fps,frames):
    meta=probe(path)
    videos=[s for s in meta["streams"] if s["codec_type"]=="video"]
    if len(videos)!=1:
        fail("expected exactly one video stream")
    v=videos[0]
    actual=(v.get("width"),v.get("height"),Fraction(v.get("r_frame_rate","0/1")),int(v.get("nb_read_frames","-1")))
    if actual!=(width,height,Fraction(fps),frames):
        fail(f"video frame/dimension/rate mismatch: {actual!r}")
    if Fraction(v.get("avg_frame_rate","0/1"))!=Fraction(fps):
        fail("video average frame rate mismatch")
    if v.get("codec_name")!="h264" or v.get("pix_fmt")!="yuv420p":
        fail("video codec/pixel format mismatch")
    if v.get("color_space")!="bt709" or v.get("color_primaries")!="bt709" or v.get("color_transfer")!="bt709":
        fail("video color metadata mismatch")
    if abs(float(v.get("duration",meta["format"]["duration"]))-frames/fps)>1/fps+.002:
        fail("video duration mismatch")
    raw=command([executable("ffprobe"),"-v","error","-protocol_whitelist","file,pipe","-f","mov",
                 "-select_streams","v:0","-show_entries","frame=best_effort_timestamp","-of","json",str(path)],timeout=120)
    pts=json.loads(raw)["frames"]
    base=Fraction(v["time_base"])
    if len(pts)!=frames or any(Fraction(int(frame.get("best_effort_timestamp",-1)))*base!=Fraction(i)/fps for i,frame in enumerate(pts)):
        fail("video presentation timestamps are not exactly frame-addressed")
    return meta


class Cancellation:
    def __init__(self):
        self.event=threading.Event()
        self.lock=threading.Lock()
        self.process=None

    def check(self):
        if self.event.is_set():
            raise Cancelled("export cancelled; complete chunks preserved")

    def attach(self,proc):
        with self.lock:
            self.process=proc
            if self.event.is_set():
                proc.terminate()

    def detach(self):
        with self.lock:
            self.process=None

    def cancel(self):
        self.event.set()
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()


@contextmanager
def locked_job(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0,2)
        if stream.tell()==0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        if os.name=="nt":
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:
                raise AtlasError("another render job is active") from exc
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:
                raise AtlasError("another render job is active") from exc
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(),fcntl.LOCK_UN)


def srt_stamp(frame,fps):
    ms=frame*1000//fps
    h,ms=divmod(ms,3600000)
    m,ms=divmod(ms,60000)
    s,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def captions(project):
    overlays=sorted((o for s in project.scenes for o in s.overlays if o.type=="caption"),key=lambda o:(o.start_frame,o.end_frame,o.id))
    end=0
    lines=[]
    for i,o in enumerate(overlays,1):
        if o.start_frame<end or o.end_frame>project.settings.frames:
            fail("caption intervals overlap or exceed duration")
        end=o.end_frame
        text=o.text.replace("\r"," ").replace("\n"," ")
        lines.append(f"{i}\n{srt_stamp(o.start_frame,project.settings.fps)} --> {srt_stamp(o.end_frame,project.settings.fps)}\n{text}\n")
    return "\n".join(lines).encode("utf-8")


def fingerprint(atlas,profile,version,dimensions):
    p=atlas.project
    dependencies={m:importlib.metadata.version(m) for m in ("aetheratlas","skia-python","shapely","pyproj","fonttools","numpy")}
    code_root=Path(__file__).parent
    code_hashes={name.name:file_sha(name) for name in sorted(code_root.glob("*.py"))}
    value={"renderer_code_sha256":code_hashes,"project":atlas.project_hash,"datasets":{d.id:d.sha256 for d in p.datasets},"assets":atlas.asset_hashes,
           "profile":profile,"dimensions":dimensions,"fps":p.settings.fps,"frames":p.settings.frames,"seed":p.settings.seed,
           "encoder":version,"codec":"libx264","pix_fmt":"yuv420p","color":"bt709","color_conversion":"sRGB EOTF -> BT.709 OETF -> limited-range YCbCr","chunk_seconds":CHUNK_SECONDS,
           "runtime":platform.platform(),"python":platform.python_version(),"dependencies":dependencies,
           "narration":file_sha(local_path(atlas.root,p.narration)) if p.narration else None}
    return sha(canonical(value)),value


def video_filter():
    # Invert the sRGB transfer, apply BT.709 OETF, then convert encoded RGB
    # to limited-range YCbCr with the BT.709 matrix. No metadata-only retag.
    linear="if(lte(val/255,0.04045),val/255/12.92,pow((val/255+0.055)/1.055,2.4))"
    transfer=f"255*if(lt({linear},0.018),4.5*({linear}),1.099*pow({linear},0.45)-0.099)"
    lut=":".join(f"{channel}='{transfer}'" for channel in "rgb")
    return ("format=rgb24,lutrgb="+lut+",scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
            "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709")


def encode_chunk(atlas,start,end,profile,width,height,fps,target,cancel,progress):
    ffmpeg=executable("ffmpeg")
    part=target.with_suffix(".part.mp4")
    log=target.with_suffix(".log")
    part.unlink(missing_ok=True)
    args=[ffmpeg,"-hide_banner","-loglevel","error","-nostdin","-y","-f","image2pipe","-vcodec","png","-framerate",str(fps),"-i","pipe:0",
          "-an","-c:v","libx264","-preset","fast","-crf","20","-vf",video_filter(),
          "-pix_fmt","yuv420p","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-color_range","tv","-threads","2",str(part)]
    with log.open("wb") as errors:
        proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=errors)
        cancel.attach(proc)
        try:
            for frame in range(start,end):
                cancel.check()
                proc.stdin.write(render_frame(atlas.compile(frame,profile).display))
            proc.stdin.close()
            if proc.wait(timeout=120)!=0:
                cancel.check()
                fail("FFmpeg chunk failed; see "+log.name)
        except (BrokenPipeError,OSError) as exc:
            cancel.check()
            raise AtlasError(f"FFmpeg pipe failed: {exc}; see {log.name}") from exc
        finally:
            if proc.stdin and not proc.stdin.closed:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            cancel.detach()
    cancel.check()
    checked_video(part,width,height,fps,end-start)
    os.replace(part,target)
    return args


def run_cancelable(args,cancel,cwd,log):
    with log.open("wb") as errors:
        proc=subprocess.Popen(args,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=errors)
        cancel.attach(proc)
        try:
            status=proc.wait(timeout=300)
            cancel.check()
            if status:
                fail(f"FFmpeg finalization failed: {log.name}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            cancel.detach()


def cache_usage(root):
    total=0
    if root.exists():
        for directory,dirs,files in os.walk(root,followlinks=False):
            for name in dirs+files:
                path=Path(directory)/name
                if path.is_symlink():
                    fail("symlink in generated video cache")
            for name in files:
                total+=(Path(directory)/name).stat().st_size
    return total


def purge_cache(workspace):
    root=Path(workspace).resolve()
    if root.is_file():
        root=root.parent
    cache=local_path(root,"cache/video",exists=False)
    with locked_job(local_path(root,"cache/video.lock",exists=False)):
        size=cache_usage(cache)
        if cache.exists():
            shutil.rmtree(cache)
    return size


def render_video(workspace,profile="draft",*,workers=1,resume=False,overwrite=False,cancel=None,progress=None,cache_mib=DEFAULT_CACHE_MIB):
    if workers!=1:
        fail("this release lane supports one bounded CPU worker")
    if type(cache_mib) is not int or not 32<=cache_mib<=32768:
        fail("cache cap must be an integer from 32 to 32768 MiB")
    atlas=workspace if isinstance(workspace,Atlas) else Atlas(workspace)
    cancel=cancel or Cancellation()
    progress=progress or (lambda done,total: None)
    p=atlas.project
    fps,n=p.settings.fps,p.settings.frames
    frame=atlas.compile(0,profile)
    width,height=frame.display.width,frame.display.height
    if width%2 or height%2:
        fail("H.264 output dimensions must be even")
    version=encoder_version()
    key,parameters=fingerprint(atlas,profile,version,[width,height])
    exports=local_path(atlas.root,"exports",exists=False)
    exports.mkdir(exist_ok=True)
    cache_root=local_path(atlas.root,"cache/video",exists=False)
    work=local_path(atlas.root,"cache/video/"+key,exists=False)
    work.mkdir(parents=True,exist_ok=True)
    cap=cache_mib*1024*1024
    output=local_path(atlas.root,f"exports/{p.id}-{profile}.mp4",exists=False)
    manifest=output.with_suffix(".segment.json")
    pending=work/"publication.json"
    with locked_job(local_path(atlas.root,"cache/video.lock",exists=False)):
        if cache_usage(cache_root)>cap:
            fail("video cache exceeds configured cap; use cache purge or increase --cache-mib")
        if output.exists() and not overwrite:
            if resume:
                from .segment import Segment
                # Recover only a fully verified publication belonging to this exact fingerprint.
                for candidate in (manifest,pending):
                    if not candidate.is_file():
                        continue
                    try:
                        existing=read_json(candidate)
                        Segment.model_validate(existing)
                        valid=(existing.get("fingerprint")==key and existing.get("mp4")==output.name
                               and existing.get("poster")==output.with_suffix(".png").name
                               and existing.get("captions")==output.with_suffix(".srt").name
                               and existing.get("mp4_sha256")==file_sha(output)
                               and all(output.with_suffix(ext).is_file() and existing.get(field)==file_sha(output.with_suffix(ext))
                                       for ext,field in ((".png","poster_sha256"),(".srt","captions_sha256"))))
                        if not valid:
                            continue
                        checked_video(output,width,height,fps,n)
                    except (AtlasError,OSError,ValueError,KeyError):
                        continue
                    if candidate==pending:
                        atomic_write(manifest,canonical(existing))
                    pending.unlink(missing_ok=True)
                    progress(n,n)
                    return output,existing
            fail("output exists; use --overwrite or resume an identical verified export")
        estimate=max(16*1024*1024,int(n/fps*width*height*.8))
        if shutil.disk_usage(work).free<estimate:
            fail(f"insufficient free disk (conservative estimated {estimate} bytes)")
        started=time.monotonic()
        chunk_paths=[]
        commands=[]
        for start in range(0,n,CHUNK_SECONDS*fps):
            cancel.check()
            end=min(n,start+CHUNK_SECONDS*fps)
            target=work/f"chunk-{start:06d}.mp4"
            meta=target.with_suffix(".json")
            valid=False
            if resume and target.is_file() and meta.is_file():
                try:
                    rec=read_json(meta)
                    valid=(rec.get("fingerprint")==key and rec.get("start")==start and rec.get("end")==end and rec.get("sha256")==file_sha(target))
                    if valid:
                        checked_video(target,width,height,fps,end-start)
                except (AtlasError,OSError,ValueError,KeyError):
                    valid=False
            if not valid:
                target.unlink(missing_ok=True)
                meta.unlink(missing_ok=True)
                try:
                    args=encode_chunk(atlas,start,end,profile,width,height,fps,target,cancel,lambda done:progress(done,n))
                finally:
                    target.with_suffix(".part.mp4").unlink(missing_ok=True)
                if cache_usage(cache_root)>cap:
                    target.unlink(missing_ok=True)
                    fail("video cache cap exceeded; prior verified chunks preserved")
                commands.append(args)
                atomic_write(meta,canonical({"fingerprint":key,"start":start,"end":end,"sha256":file_sha(target),"command":args}))
                progress(end,n)
            else:
                commands.append(rec["command"])
                progress(end,n)
            chunk_paths.append(target)
        concat=work/"concat.txt"
        atomic_write(concat,"".join("file '"+x.name+"'\n" for x in chunk_paths).encode())
        part=local_path(atlas.root,"exports/.joined-"+key+".part.mp4",exists=False)
        part.unlink(missing_ok=True)
        args=[executable("ffmpeg"),"-hide_banner","-loglevel","error","-nostdin","-y","-protocol_whitelist","file,pipe","-f","concat","-safe","1","-i",str(concat)]
        if p.narration:
            audio=local_path(atlas.root,p.narration)
            # Lock the exact bytes into this render job, force a non-playlist demuxer,
            # and prohibit network protocols regardless of filename/content.
            audio_data=audio.read_bytes()
            if len(audio_data)>256*1024*1024 or sha(audio_data)!=parameters["narration"]:
                fail("narration changed after job started or exceeds byte cap")
            locked_audio=work/("narration"+audio.suffix.lower())
            if cache_usage(cache_root)+len(audio_data)>cap and not locked_audio.exists():
                fail("narration snapshot exceeds remaining cache budget")
            atomic_write(locked_audio,audio_data)
            args += ["-protocol_whitelist","file,pipe","-f","wav" if audio.suffix.lower()==".wav" else "mp3",
                     "-i",str(locked_audio),"-map","0:v:0","-map","1:a:0","-af","apad","-t",f"{n/fps:.9f}","-c:a","aac","-ar","48000"]
        else:
            args += ["-map","0:v:0","-an"]
        args += ["-c:v","copy","-movflags","+faststart",str(part)]
        try:
            run_cancelable(args,cancel,work,work/"concat.log")
            info=checked_video(part,width,height,fps,n)
            audio_streams=[s for s in info["streams"] if s["codec_type"]=="audio"]
            if bool(audio_streams)!=bool(p.narration):
                fail("audio stream mismatch")
            if audio_streams and abs(float(audio_streams[0].get("duration",n/fps))-n/fps)>0.1:
                fail("audio duration mismatch")
            cancel.check()
            poster=output.with_suffix(".png")
            caption_path=output.with_suffix(".srt")
            if not overwrite and not resume and any(path.exists() for path in (poster,caption_path,manifest)):
                fail("export companion already exists; use --resume or --overwrite")
            atomic_write(poster,render_frame(frame.display),overwrite=overwrite or resume)
            atomic_write(caption_path,captions(p),overwrite=overwrite or resume)
            source_ids=sorted({s.id for s in p.sources})
            result={"schema_version":1,"segment_id":p.id+"-"+profile,"mp4":output.name,"mp4_sha256":file_sha(part),
                    "width":width,"height":height,"fps":{"numerator":fps,"denominator":1},"frames":n,
                    "duration":{"numerator":n,"denominator":fps},"pixel_format":"yuv420p","color_space":"bt709","alpha":False,
                    "audio":None if not audio_streams else {"channels":audio_streams[0]["channels"],"sample_rate":int(audio_streams[0]["sample_rate"])},
                    "captions":caption_path.name,"captions_sha256":file_sha(caption_path),
                    "poster":poster.name,"poster_sha256":file_sha(poster),"source_ids":source_ids,
                    "sources":[s.model_dump(mode="json") for s in p.sources],"fingerprint":key,"parameters":parameters,
                    "geometry_repairs":atlas.repairs,"commands":commands+[args],"elapsed_seconds":time.monotonic()-started}
            atomic_write(pending,canonical(result))
            if overwrite:
                os.replace(part,output)
            else:
                os.link(part,output)
                part.unlink()
            atomic_write(manifest,canonical(result))
            pending.unlink(missing_ok=True)
            return output,result
        finally:
            part.unlink(missing_ok=True)
