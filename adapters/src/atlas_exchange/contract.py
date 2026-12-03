"""Fail-closed, independently implemented v1 media exchange reader.

Only the standard library is needed. Actual MP4 media probing requires an
explicitly installed ffprobe. No project code or remote source is executed.
"""
from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import hashlib,json,math,re,struct,subprocess,shutil

MAX_MANIFEST=10*1024*1024
MAX_MEDIA=2*1024*1024*1024
HEX=re.compile(r"^[0-9a-f]{64}$")
KEYS={"schema_version","id","kind","title","qualification","width","height","fps","frames","duration","source_frame","alpha","pixel_format","color_space","audio","media","poster","captions","source_ids","sources","producer_sha256","files"}

class ExchangeError(ValueError):pass

def fail(msg):raise ExchangeError(msg)

def pairs(items):
    result={}
    for k,v in items:
        if k in result:fail("duplicate manifest key: "+k)
        result[k]=v
    return result

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def safe(root,name):
    if not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}",name) or name in (".","..") or name.endswith((".", " ")):
        fail("unsafe flat bundle filename")
    if name.split(".")[0].upper() in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}:fail("reserved filename")
    p=root/name
    if p.is_symlink() or not p.is_file() or p.resolve().parent!=root:fail("missing or unsafe media file: "+name)
    return p

def ratio(value):
    if not isinstance(value,dict) or set(value)!={"numerator","denominator"} or any(type(v) is not int or not 1<=v<=10**12 for v in value.values()):fail("invalid positive rational")
    return Fraction(value["numerator"],value["denominator"])

def integer(v,lo,hi,name):
    if type(v) is not int or not lo<=v<=hi:fail("invalid "+name)
    return v

def png_info(path):
    with path.open("rb") as f:raw=f.read(33)
    if len(raw)!=33 or raw[:8]!=b"\x89PNG\r\n\x1a\n" or raw[8:16]!=b"\0\0\0\rIHDR":fail("invalid PNG header")
    w,h,depth,kind=struct.unpack(">IIBB",raw[16:26])
    if depth!=8 or kind not in (2,6):fail("expected RGB/RGBA8 PNG")
    import zlib
    if struct.unpack(">I",raw[29:33])[0]!=zlib.crc32(raw[12:29]):fail("invalid PNG header CRC")
    return w,h,kind==6

@dataclass(frozen=True)
class Bundle:
    root:Path
    manifest:dict
    @property
    def fps(self):return ratio(self.manifest["fps"])
    @property
    def duration(self):return ratio(self.manifest["duration"])
    @property
    def media(self):return safe(self.root,self.manifest["media"])
    @property
    def poster(self):return safe(self.root,self.manifest["poster"])
    def source_line(self):
        return "Sources: "+"; ".join(s["title"]+" ("+s["rights"]+")" for s in self.manifest["sources"])
    def verify_video(self):
        m=self.manifest
        if m["kind"]!="clip":return
        exe=shutil.which("ffprobe")
        if not exe:fail("ffprobe missing; install FFmpeg locally before verifying clip")
        command=[exe,"-v","error","-protocol_whitelist","file,pipe","-f","mov","-count_frames","-show_streams","-show_format","-of","json",str(self.media)]
        try:data=json.loads(subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=180).stdout)
        except (subprocess.SubprocessError,ValueError) as e:raise ExchangeError("ffprobe rejected exchange clip") from e
        videos=[v for v in data["streams"] if v["codec_type"]=="video"];audios=[v for v in data["streams"] if v["codec_type"]=="audio"]
        if len(videos)!=1:fail("expected one video stream")
        v=videos[0]
        if (v["width"],v["height"],Fraction(v["r_frame_rate"]),Fraction(v["avg_frame_rate"]),int(v["nb_read_frames"]),v["codec_name"],v["pix_fmt"])!=(m["width"],m["height"],self.fps,self.fps,m["frames"],"h264","yuv420p"):fail("video frame/rate/dimensions/codec mismatch")
        if any(v.get(k)!="bt709" for k in ("color_space","color_primaries","color_transfer")):fail("video color mismatch")
        if bool(audios)!=bool(m["audio"]) or len(audios)>1:fail("audio stream mismatch")
        if audios and (audios[0]["channels"],int(audios[0]["sample_rate"]))!=(m["audio"]["channels"],m["audio"]["sample_rate"]):fail("audio format mismatch")
        raw=subprocess.run([exe,"-v","error","-protocol_whitelist","file,pipe","-f","mov","-select_streams","v:0","-show_entries","frame=best_effort_timestamp","-of","json",str(self.media)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=180).stdout
        pts=json.loads(raw)["frames"];base=Fraction(v["time_base"])
        if len(pts)!=m["frames"] or any(int(p["best_effort_timestamp"])*base!=Fraction(i)/self.fps for i,p in enumerate(pts)):fail("video PTS mismatch")

def load(path,*,verify_video=True):
    path=Path(path).resolve()
    if path.is_dir():path=path/"exchange.json"
    root=path.parent
    if path.name!="exchange.json" or path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_MANIFEST:fail("expected bounded exchange.json")
    try:m=json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=pairs,parse_constant=lambda v:fail("nonfinite JSON"))
    except (UnicodeError,json.JSONDecodeError,RecursionError) as e:raise ExchangeError("invalid exchange JSON") from e
    if not isinstance(m,dict) or set(m)!=KEYS or type(m["schema_version"]) is not int or m["schema_version"]!=1:fail("unsupported exchange manifest schema")
    for k,cap in (("id",200),("title",500),("qualification",4000)):
        if not isinstance(m[k],str) or not m[k].strip() or len(m[k])>cap:fail("invalid "+k)
    w=integer(m["width"],2,8192,"width");h=integer(m["height"],2,8192,"height")
    if w*h>3840*2160:fail("exchange pixel budget")
    n=integer(m["frames"],1,54000,"frame count");integer(m["source_frame"],0,54000,"source frame")
    fps=ratio(m["fps"])
    if not 1<=fps<=120 or ratio(m["duration"])!=n/fps:fail("duration/frame rate mismatch")
    if not isinstance(m["producer_sha256"],str) or not HEX.fullmatch(m["producer_sha256"]):fail("invalid producer digest")
    if type(m["alpha"]) is not bool:fail("alpha must be boolean")
    if m["kind"]=="plate":
        if (m["media"],m["poster"],m["captions"],m["pixel_format"],m["color_space"],m["audio"])!=("plate.png","plate.png",None,"rgba8","srgb",None):fail("invalid plate contract")
        expected={"plate.png","plate.svg","metadata.json"}
    elif m["kind"]=="clip":
        if (m["media"],m["poster"],m["captions"],m["pixel_format"],m["color_space"],m["alpha"])!=("clip.mp4","poster.png","captions.srt","yuv420p","bt709",False) or w%2 or h%2:fail("invalid clip contract")
        expected={"clip.mp4","poster.png","captions.srt"}
        if m["audio"] is not None:
            a=m["audio"]
            if not isinstance(a,dict) or set(a)!={"channels","sample_rate"}:fail("invalid audio metadata")
            integer(a["channels"],1,32,"audio channels");integer(a["sample_rate"],8000,192000,"sample rate")
    else:fail("unknown exchange media kind")
    if not isinstance(m["files"],dict) or set(m["files"])!=expected:fail("unexpected exchange inventory")
    for name,record in m["files"].items():
        if not isinstance(record,dict) or set(record)!={"sha256","bytes"} or not isinstance(record["sha256"],str) or not HEX.fullmatch(record["sha256"]):fail("invalid file record")
        p=safe(root,name)
        if p.stat().st_size!=integer(record["bytes"],0,MAX_MEDIA,"media bytes") or digest(p)!=record["sha256"]:fail("exchange file digest or length mismatch: "+name)
    pw,ph,channel=png_info(safe(root,m["poster"]))
    if (pw,ph)!=(w,h) or (m["alpha"] and not channel):fail("PNG dimensions/alpha channel mismatch")
    if not isinstance(m["sources"],list) or not 1<=len(m["sources"])<=1000:fail("source inventory required")
    ids=[]
    for s in m["sources"]:
        if not isinstance(s,dict) or any(not isinstance(s.get(k),str) or not s[k].strip() for k in ("id","title","rights","locator")):fail("incomplete source record")
        ids.append(s["id"])
    if len(set(ids))!=len(ids) or m["source_ids"]!=sorted(ids):fail("source ID mismatch")
    b=Bundle(root,m)
    if verify_video:b.verify_video()
    return b

def frame_alignment(bundle,target_fps,*,start_frame=0):
    """No implicit resampling; exact same-rate clip or exact plate hold."""
    rate=Fraction(target_fps)
    if not 1<=rate<=120 or type(start_frame) is not int or start_frame<0:fail("invalid target timeline")
    if bundle.manifest["kind"]=="clip" and rate!=bundle.fps:fail("clip FPS mismatch; explicit external conversion required")
    count=bundle.duration*rate
    if count.denominator!=1:fail("duration does not align exactly to target frames")
    return {"start_frame":start_frame,"end_frame":start_frame+int(count),"frames":int(count),"fps":{"numerator":rate.numerator,"denominator":rate.denominator}}
