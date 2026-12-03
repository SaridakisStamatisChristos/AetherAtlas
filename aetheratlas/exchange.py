"""Atlas-owned producer of portable, immutable exchange bundles.

The independently installable stdlib consumer lives in adapters/. A bundle
contains media plus a versioned manifest, never executable instructions.
No silent timing, scaling, alpha or source transformations.
"""
from __future__ import annotations
from pathlib import Path
import io
import os
import shutil
import tempfile
from fractions import Fraction
from PIL import Image
from .project import canonical,sha,file_sha,atomic_write,local_path,read_json,fail,Source
from .render import render_frame
from .segment import read_segment
from .video import checked_video

MAX_MEDIA=2*1024*1024*1024

def rational(value):
    v=Fraction(value)
    return {"numerator":v.numerator,"denominator":v.denominator}

def sources(values):
    out=[Source.model_validate(v.model_dump(mode="json") if isinstance(v,Source) else v).model_dump(mode="json") for v in values]
    if not out or len({s["id"] for s in out})!=len(out):fail("exchange requires unique source records")
    return sorted(out,key=lambda s:s["id"])

def copy_verified(src,dst,digest):
    src=Path(src)
    if src.stat().st_size>MAX_MEDIA or file_sha(src)!=digest:fail("exchange input hash or size mismatch")
    shutil.copyfile(src,dst)
    if file_sha(dst)!=digest or file_sha(src)!=digest:fail("exchange input changed during copy")

def publish(destination,record,assets):
    dest=Path(destination).resolve()
    if dest.exists():fail("exchange destination exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-exchange-",dir=dest.parent))
    try:
        inventory={}
        for name,(value,digest) in assets.items():
            path=local_path(stage,name,exists=False)
            path.parent.mkdir(parents=True,exist_ok=True)
            if isinstance(value,bytes):
                if len(value)>MAX_MEDIA or sha(value)!=digest:fail("exchange generated media hash mismatch")
                atomic_write(path,value,overwrite=False)
            else:copy_verified(value,path,digest)
            inventory[name]={"sha256":digest,"bytes":path.stat().st_size}
        record={**record,"schema_version":1,"files":inventory}
        atomic_write(stage/"exchange.json",canonical(record),overwrite=False)
        if dest.exists():fail("exchange destination appeared during publish")
        os.rename(stage,dest)
        return record
    finally:
        if stage.exists():shutil.rmtree(stage)

def plate(workspace,destination,*,frame=0,profile="hd",cinematic=False,transparent=False,hold_frames=1):
    if type(hold_frames) is not int or not 1<=hold_frames<=54000:fail("plate hold must be 1–54000 integer frames")
    if cinematic:
        from .cinematic import Cinema
        c=Cinema(workspace);d,m=c.compile(frame,profile,transparent=transparent)
        fps=c.film.settings.fps
        ids=m["source_ids"];records=sources(c.sources[id] for id in ids)
        title=c.film.title;qualification=c.film.qualification
        fingerprint=c.hash
    else:
        from .scene import Atlas
        c=Atlas(workspace);s=c.compile(frame,profile,transparent=transparent)
        d,m=s.display,s.metadata;fps=c.project.settings.fps
        # Include full source inventory so exported attribution never drops
        # source metadata merely because a layer is currently invisible.
        records=sources(c.project.sources)
        title=c.project.title;qualification="Geographic plate; consult source roles and original project metadata."
        fingerprint=c.project_hash
    raw=render_frame(d);svg=d.svg();metadata=canonical(m)
    with Image.open(io.BytesIO(raw)) as im:
        if im.size!=(d.width,d.height):fail("plate dimensions disagree")
        rgba=im.convert("RGBA");alpha=rgba.getchannel("A").getextrema()[0]<255
    if transparent and not alpha:fail("requested transparent plate rendered without transparent pixels")
    rec={"id":"plate-"+fingerprint[:16]+"-"+str(frame),"kind":"plate","title":title,"qualification":qualification,
         "width":d.width,"height":d.height,"fps":rational(fps),"frames":hold_frames,"duration":rational(Fraction(hold_frames,fps)),
         "source_frame":frame,"alpha":alpha,"pixel_format":"rgba8","color_space":"srgb","audio":None,
         "media":"plate.png","poster":"plate.png","captions":None,"source_ids":[v["id"] for v in records],"sources":records,
         "producer_sha256":fingerprint}
    return publish(destination,rec,{"plate.png":(raw,sha(raw)),"plate.svg":(svg,sha(svg)),"metadata.json":(metadata,sha(metadata))})

def clip(manifest,destination,*,cinematic=False):
    p=Path(manifest).resolve();root=p.parent
    if cinematic:
        m=read_json(p)
        if m.get("schema_version")!=1 or set(m.get("files",{}))!={"film.mp4","poster.png","contact.png","captions.srt"}:fail("invalid cinematic movie manifest")
        fps=Fraction(m["fps"]);frames=m["frames"];w=m["width"];h=m["height"]
        if type(frames) is not int or type(w) is not int or type(h) is not int or min(frames,w,h)<=0 or fps<=0:fail("invalid cinematic timing")
        if m["duration"]!={"numerator":frames,"denominator":int(fps)}:fail("cinematic duration mismatch")
        inventory=m["files"];media="film.mp4";poster="poster.png";captions="captions.srt"
        records=sources(m["sources"]);qualification=m["qualification"];fingerprint=m["film_sha256"]
        id="cinema-"+fingerprint[:16];title="Cinematic film"
        audio=m["audio"]
    else:
        s=read_segment(p);fps=Fraction(s.fps.numerator,s.fps.denominator);frames=s.frames;w=s.width;h=s.height
        media,poster,captions=s.mp4,s.poster,s.captions
        inventory={media:s.mp4_sha256,poster:s.poster_sha256,captions:s.captions_sha256}
        records=sources(s.sources);qualification="Portable cartographic segment; preserve source attribution."
        fingerprint=s.fingerprint;id=s.segment_id;title=s.segment_id
        audio=s.audio.model_dump(mode="json") if s.audio else None
    paths={name:local_path(root,name) for name in inventory}
    for name,digest in inventory.items():
        if paths[name].stat().st_size>MAX_MEDIA or file_sha(paths[name])!=digest:fail("movie companion hash mismatch")
    info=checked_video(paths[media],w,h,fps,frames)
    stream=[s for s in info["streams"] if s["codec_type"]=="audio"]
    if bool(stream)!=bool(audio) or len(stream)>1:fail("exchange audio inventory mismatch")
    if stream:
        actual={"channels":stream[0]["channels"],"sample_rate":int(stream[0]["sample_rate"])}
        if any(actual[k]!=audio[k] for k in actual):fail("exchange audio metadata mismatch")
    else:actual=None
    with Image.open(paths[poster]) as im:
        if im.size!=(w,h):fail("exchange poster dimensions mismatch")
        im.verify()
    record={"id":id,"kind":"clip","title":title,"qualification":qualification,"width":w,"height":h,"fps":rational(fps),
         "frames":frames,"duration":rational(Fraction(frames)/fps),"source_frame":0,"alpha":False,
         "pixel_format":"yuv420p","color_space":"bt709","audio":actual,"media":"clip.mp4","poster":"poster.png","captions":"captions.srt",
         "source_ids":[v["id"] for v in records],"sources":records,"producer_sha256":fingerprint}
    return publish(destination,record,{"clip.mp4":(paths[media],inventory[media]),"poster.png":(paths[poster],inventory[poster]),"captions.srt":(paths[captions],inventory[captions])})
