"""Long-form local film assembly, with per-shot content-addressed chunks.

Single-frame compilation is the only producer of rendered pixels. Verified
H.264 chunks may be reused across unrelated chapter/shot edits. Publication
is staged; an existing output is never overwritten. Local single writer.
"""
from __future__ import annotations
from pathlib import Path
import math,os,shutil,tempfile,subprocess,time,io
import importlib.metadata
import platform
from PIL import Image,ImageOps
from .project import canonical,sha,file_sha,atomic_write,local_path,read_json,fail,AtlasError
from .cinematic import Cinema,dimensions
from .cinematic_camera import sample
from .render import render_frame
from .video import executable,encoder_version,video_filter,checked_video,locked_job,cache_usage,Cancellation,run_cancelable,Cancelled

CHUNK_SECONDS=5

def engine_identity():
    try:rasterio_version=importlib.metadata.version("rasterio")
    except importlib.metadata.PackageNotFoundError:rasterio_version=None
    return {"code":{p.name:file_sha(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
            "deps":{m:importlib.metadata.version(m) for m in ("skia-python","pillow","numpy","shapely","pyproj","fonttools")},
            "rasterio":rasterio_version,"runtime":platform.platform(),"python":platform.python_version(),"ffmpeg":encoder_version()}

def shot_identity(cinema,chapter,shot,profile,engine):
    value={"schema_version":1,"film_title":cinema.film.title,"qualification":cinema.film.qualification,
           "chapter_title":chapter.title,"shot":shot.model_dump(mode="json"),"source_records":[cinema.sources[id].model_dump(mode="json") for id in shot.sources],
           "fps":cinema.film.settings.fps,"dimensions":list(dimensions(cinema.film.settings,profile)),"profile":profile,
           "assets":cinema.assets,"engine":engine,"chunk_seconds":CHUNK_SECONDS,"encoder":{"codec":"libx264","crf":20,"pixel_format":"yuv420p","color":"bt709"}}
    if shot.kind=="plate":value["base_project_sha256"]=cinema.atlas.project_hash
    if shot.terrain:value["terrain"]=cinema.terrain[shot.id][1]
    return sha(canonical(value))

def select(cinema,chapter=None,shot=None):
    if chapter and shot:fail("choose chapter or shot, not both")
    selected=[(a,b,c,s) for a,b,c,s in cinema.shots if (not chapter or c.id==chapter) and (not shot or s.id==shot)]
    if not selected:fail("unknown chapter or shot")
    return selected

def content_key(shot,local):
    camera=sample(shot.camera,local)
    # Exact state only; no quantization or frame skipping.
    if shot.kind=="archive":
        phase=min(local,24+shot.overlay_motion_blur)
    else:phase=0
    fade=min(local,shot.fade_frames) if shot.transition=="editorial-fade" else 0
    return canonical([camera,phase,fade])

def encode(cinema,shot,global_start,start,end,profile,w,h,fps,target,cancel):
    part=target.with_suffix(".part.mp4");log=target.with_suffix(".log")
    part.unlink(missing_ok=True)
    still=target.with_suffix(".still.png")
    # Constant-content chunks use the exact same single frame; ffmpeg repeats
    # it for the declared count, rather than repeatedly compiling identical pixels.
    static=all(content_key(shot,i)==content_key(shot,start) for i in range(start+1,end))
    args=[executable("ffmpeg"),"-hide_banner","-loglevel","error","-nostdin","-y"]
    if static:
        atomic_write(still,render_frame(cinema.compile(global_start+start,profile)[0]))
        args+=["-loop","1","-framerate",str(fps),"-i",str(still)]
    else:
        args+=["-f","image2pipe","-vcodec","png","-framerate",str(fps),"-i","pipe:0"]
    args+=["-frames:v",str(end-start),"-an","-c:v","libx264","-preset","fast","-crf","20","-vf",video_filter(),"-pix_fmt","yuv420p",
           "-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-color_range","tv","-threads","2",str(part)]
    try:
        if static:
            cancel.check()
            run_cancelable(args,cancel,target.parent,log)
        else:
            with log.open("wb") as errors:
                proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=errors)
                cancel.attach(proc)
                try:
                    last=None;png=None
                    for frame in range(start,end):
                        cancel.check();key=content_key(shot,frame)
                        if key!=last:
                            png=render_frame(cinema.compile(global_start+frame,profile)[0]);last=key
                        proc.stdin.write(png)
                    proc.stdin.close()
                    if proc.wait(timeout=180)!=0:cancel.check();fail("cinematic FFmpeg chunk failed: "+log.name)
                except (BrokenPipeError,OSError) as exc:
                    cancel.check();raise AtlasError(f"cinematic encoder pipe failed: {exc}") from exc
                finally:
                    if proc.stdin and not proc.stdin.closed:
                        try:proc.stdin.close()
                        except OSError:pass
                    if proc.poll() is None:
                        proc.terminate()
                        try:proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:proc.kill();proc.wait()
                    cancel.detach()
        cancel.check()
        checked_video(part,w,h,fps,end-start)
        os.replace(part,target)
    finally:
        part.unlink(missing_ok=True);still.unlink(missing_ok=True)
    return static

def contact_sheet(cinema,selected,profile):
    from .render import DisplayList,rect,text,fit_text
    from .globe import png_uri
    # Bounded contact sheet: sample at most 60 chapter/shot entries,
    # full timing/source inventory remains in manifest.
    from .cinematic import CinemaDisplay
    chosen=selected[:60]
    count=len(chosen);cols=min(3,count);rows=math.ceil(count/cols)
    width=cols*420;height=rows*280+62
    elements=[rect(0,0,width,height,"#142b3a"),text(18,30,"AETHERATLAS / SHOT CONTACT SHEET",18,"#e7cc99")]
    for i,(a,b,c,s) in enumerate(chosen):
        x=i%cols*420;y=48+i//cols*280
        d,_=cinema.compile(a,"low");raw=render_frame(d)
        im=Image.open(io.BytesIO(raw)).convert("RGBA");im.thumbnail((396,224),Image.Resampling.LANCZOS)
        import numpy as np
        from .render import element
        elements.append(element("image",x=x+(420-im.width)/2,y=y,width=im.width,height=im.height,**{"xlink:href":png_uri(np.asarray(im))}))
        title,sz=fit_text(s.title,15,396,"sans",minimum=10)
        elements.append(text(x+12,y+244,title,sz,"#ffffff"))
        elements.append(text(x+12,y+262,f"{s.id}  /  frames {a}–{b-1}",10,"#b8cbd3"))
    return render_frame(CinemaDisplay(width,height,"Shot contact sheet",(),tuple(elements)))

def concat_list(counts,fps):
    """Round cumulative boundaries, not independent chunk durations.

    concat demuxer takes integer microseconds. Cumulative rounding keeps
    every boundary within half a microsecond of its exact rational time.
    """
    from fractions import Fraction
    lines=[];frames=0;prev=0
    for i,n in enumerate(counts):
        frames+=n
        micros=round(Fraction(frames*1_000_000,fps))
        duration=micros-prev;prev=micros
        lines.append(f"file 'part-{i:06d}.mp4'\nduration {duration//1000000}.{duration%1000000:06d}\n")
    return "".join(lines).encode("ascii")

def compose(workspace,destination,profile="draft",*,chapter=None,shot=None,resume=False,cache_mib=1024,cancel=None,progress=None):
    cinema=workspace if isinstance(workspace,Cinema) else Cinema(workspace);engine=engine_identity();selected=select(cinema,chapter,shot)
    if type(cache_mib) is not int or not 32<=cache_mib<=32768:fail("cinematic cache cap must be 32–32768 MiB")
    w,h=dimensions(cinema.film.settings,profile);fps=cinema.film.settings.fps
    if w%2 or h%2:fail("H.264 requires even dimensions")
    frames=sum(b-a for a,b,_,_ in selected);cancel=cancel or Cancellation();progress=progress or (lambda done,total:None)
    cap=cache_mib*1024*1024;dest=Path(destination).resolve()
    cache=local_path(cinema.root,"cache/cinema",exists=False)
    if dest.is_relative_to(cache) or dest==cinema.root or cinema.root.is_relative_to(dest):fail("cinematic output must not replace workspace or cache")
    # Manifest digest is a request identity, not a byte hash of video.
    shot_keys=[shot_identity(cinema,c,s,profile,engine) for _,_,c,s in selected]
    narration=None
    if cinema.film.narration:
        p=local_path(cinema.root,cinema.film.narration)
        narration={"path":cinema.film.narration,"sha256":file_sha(p)}
    request=sha(canonical({"film":cinema.hash,"shot_keys":shot_keys,"profile":profile,"selection":[chapter,shot],"narration":narration}))
    with locked_job(local_path(cinema.root,"cache/cinema.lock",exists=False)):
        if dest.exists():
            if not resume:fail("cinematic output already exists")
            old=read_json(local_path(dest,"manifest.json"))
            if old.get("request_sha256")!=request or (old.get("width"),old.get("height"),old.get("fps"),old.get("frames"))!=(w,h,fps,frames):fail("existing output belongs to another request")
            if set(old.get("files",{}))!={"film.mp4","poster.png","contact.png","captions.srt"}:fail("invalid cinematic output inventory")
            for name,digest in old["files"].items():
                if file_sha(local_path(dest,name))!=digest:fail("cinematic output hash mismatch: "+name)
            checked_video(dest/"film.mp4",w,h,fps,frames);progress(frames,frames)
            return old
        cache.mkdir(parents=True,exist_ok=True)
        if cache_usage(cache)>cap:fail("cinematic cache exceeds configured cap")
        dest.parent.mkdir(parents=True,exist_ok=True)
        stage=Path(tempfile.mkdtemp(prefix=".atlas-cinema-",dir=dest.parent))
        done=0;chunks=[];counts=[];records=[];started=time.monotonic()
        try:
            for (a,b,c,s),key in zip(selected,shot_keys):
                folder=local_path(cache,key+"/unused",exists=False).parent;folder.mkdir(parents=True,exist_ok=True)
                shot_record={"chapter":c.id,"shot":s.id,"input_sha256":key,"global_start":a,"global_end":b,
                             "output_start":done,"output_end":done+s.frames,"source_ids":s.sources,"chunks":[]}
                for start in range(0,s.frames,CHUNK_SECONDS*fps):
                    cancel.check();end=min(s.frames,start+CHUNK_SECONDS*fps)
                    target=folder/f"chunk-{start:06d}.mp4";meta=target.with_suffix(".json")
                    valid=False
                    if resume and target.is_file() and meta.is_file():
                        try:
                            rec=read_json(meta)
                            valid=rec.get("shot_sha256")==key and rec.get("start")==start and rec.get("end")==end and rec.get("sha256")==file_sha(target)
                            if valid:checked_video(target,w,h,fps,end-start)
                        except (AtlasError,OSError,ValueError,KeyError):valid=False
                    if not valid:
                        target.unlink(missing_ok=True);meta.unlink(missing_ok=True)
                        static=encode(cinema,s,a,start,end,profile,w,h,fps,target,cancel)
                        if cache_usage(cache)>cap:
                            target.unlink(missing_ok=True);fail("cinematic cache cap exceeded; prior chunks retained")
                        rec={"shot_sha256":key,"start":start,"end":end,"sha256":file_sha(target),"static":static}
                        atomic_write(meta,canonical(rec))
                    shot_record["chunks"].append({**rec,"reused":valid})
                    chunks.append(target);counts.append(end-start);done+=end-start;progress(done,frames)
                records.append(shot_record)
            # Copy/link verified chunks to safe relative names; concat demuxer
            # never interprets user-provided filenames or network paths.
            work=stage/"join";work.mkdir()
            for i,target in enumerate(chunks):
                name=work/f"part-{i:06d}.mp4"
                try:os.link(target,name)
                except OSError:shutil.copyfile(target,name)
            concat=work/"concat.txt"
            atomic_write(concat,concat_list(counts,fps))
            args=[executable("ffmpeg"),"-hide_banner","-loglevel","error","-nostdin","-y","-protocol_whitelist","file,pipe","-f","concat","-safe","1","-i",str(concat)]
            if narration:
                source=local_path(cinema.root,narration["path"]);raw=source.read_bytes()
                if len(raw)>256*1024*1024 or sha(raw)!=narration["sha256"]:fail("narration changed during render")
                audio=work/("narration"+source.suffix.lower());atomic_write(audio,raw)
                args+=["-protocol_whitelist","file,pipe","-ss",f"{selected[0][0]/fps:.9f}","-f","wav" if source.suffix.lower()==".wav" else "mp3","-i",str(audio),
                       "-map","0:v:0","-map","1:a:0","-af","apad","-t",f"{frames/fps:.9f}","-c:a","aac","-ar","48000"]
            else:args+=["-map","0:v:0","-an"]
            args+=["-c:v","copy","-movflags","+faststart",str(stage/"film.mp4")]
            run_cancelable(args,cancel,work,work/"concat.log")
            info=checked_video(stage/"film.mp4",w,h,fps,frames)
            audio_streams=[s for s in info["streams"] if s["codec_type"]=="audio"]
            if bool(audio_streams)!=bool(narration) or (audio_streams and abs(float(audio_streams[0].get("duration",frames/fps))-frames/fps)>.1):fail("cinematic audio duration or stream mismatch")
            atomic_write(stage/"poster.png",render_frame(cinema.compile(selected[0][0],profile)[0]))
            atomic_write(stage/"contact.png",contact_sheet(cinema,selected,profile))
            from .video import srt_stamp
            lines=[]
            for i,rec in enumerate(records,1):
                s=selected[i-1][3]
                lines.append(f"{i}\n{srt_stamp(rec['output_start'],fps)} --> {srt_stamp(rec['output_end'],fps)}\n{s.title.replace(chr(10),' ').replace(chr(13),' ')}\n")
            atomic_write(stage/"captions.srt","\n".join(lines).encode("utf-8"))
            shutil.rmtree(work)
            cancel.check()
            result={"schema_version":1,"request_sha256":request,"film_sha256":cinema.hash,"width":w,"height":h,"fps":fps,"frames":frames,
                    "duration":{"numerator":frames,"denominator":fps},"profile":profile,"selection":{"chapter":chapter,"shot":shot},
                    "audio":None if not audio_streams else {"sample_rate":int(audio_streams[0]["sample_rate"]),"channels":audio_streams[0]["channels"],"input":narration},
                    "shots":records,"sources":[s.model_dump(mode="json") for s in cinema.film.sources],"qualification":cinema.film.qualification,
                    "files":{name:file_sha(stage/name) for name in ("film.mp4","poster.png","contact.png","captions.srt")},
                    "contact_sheet_shots":min(60,len(selected)),"elapsed_seconds":time.monotonic()-started,"engine":engine}
            atomic_write(stage/"manifest.json",canonical(result))
            if dest.exists():fail("cinematic destination appeared during export")
            os.rename(stage,dest);return result
        finally:
            if stage.exists():shutil.rmtree(stage)
