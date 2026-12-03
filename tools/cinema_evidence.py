"""Measured local cinematic evidence; no synthetic benchmark claims."""
from pathlib import Path
from fractions import Fraction
import argparse,io,json,math,os,platform,subprocess,sys,time,wave
import numpy as np
from PIL import Image
from aetheratlas.project import canonical,file_sha
from aetheratlas.cinematic import Cinema,CinemaStore
from aetheratlas.cinema_demo import create_demo
from aetheratlas.cinema_movie import compose
from aetheratlas.render import render_frame
from aetheratlas.video import checked_video,executable,Cancellation,Cancelled

def peak_rss():
    if os.name!="nt":
        import resource
        return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024))
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
    c=Counters();c.cb=ctypes.sizeof(c)
    # HANDLE is pointer-sized, including the pseudo-handle returned by
    # GetCurrentProcess. Default ctypes int conversion overflows on x64.
    current=ctypes.WinDLL("kernel32",use_last_error=True).GetCurrentProcess
    current.argtypes=[]
    current.restype=wintypes.HANDLE
    info=ctypes.WinDLL("psapi",use_last_error=True).GetProcessMemoryInfo
    info.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    info.restype=wintypes.BOOL
    if not info(current(),ctypes.byref(c),c.cb):
        raise ctypes.WinError(ctypes.get_last_error())
    peak=int(c.PeakWorkingSetSize)
    if peak<=0 or peak<int(c.WorkingSetSize):
        raise RuntimeError("invalid Windows peak working set")
    return peak

def still(cinema,frame,profile,out,transparent=False):
    d,m=cinema.compile(frame,profile,transparent=transparent)
    raw=render_frame(d);out.write_bytes(raw)
    out.with_suffix(".svg").write_bytes(d.svg())
    out.with_suffix(".json").write_bytes(canonical(m))
    return raw

def decoded_frame(path,index,w,h):
    args=[executable("ffmpeg"),"-hide_banner","-loglevel","error","-nostdin","-protocol_whitelist","file,pipe","-i",str(path),
          "-vf",f"select=eq(n\\,{index}),scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24",
          "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    raw=subprocess.run(args,check=True,stdout=subprocess.PIPE,timeout=180).stdout
    assert len(raw)==w*h*3
    # Undo the BT.709 OETF and return sRGB, matching the encoder's
    # explicit sRGB->linear->BT.709 conversion (up to codec quantization).
    v=np.frombuffer(raw,dtype=np.uint8).reshape(h,w,3).astype(float)/255
    linear=np.where(v<.081,v/4.5,((v+.099)/1.099)**(1/.45))
    srgb=np.where(linear<=.0031308,12.92*linear,1.055*np.power(linear,1/2.4)-.055)
    return np.clip(srgb*255,0,255)

def fidelity(cinema,path,index,profile):
    d,_=cinema.compile(index,profile)
    a=np.asarray(Image.open(io.BytesIO(render_frame(d))).convert("RGB"),dtype=float)
    b=decoded_frame(path,index,d.width,d.height)
    diff=np.abs(a-b)
    result={"frame":index,"mean_absolute_error":float(diff.mean()),"fraction_within_24":float(np.mean(np.max(diff,axis=2)<=24))}
    assert result["mean_absolute_error"]<=6 and result["fraction_within_24"]>=.96,result
    return result

def audio(path,seconds):
    rate=48000
    with wave.open(str(path),"wb") as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate)
        t=np.arange(rate)/rate
        # Original quiet test tone, not music or historical audio.
        tone=np.rint(500*np.sin(2*np.pi*220*t)*np.minimum(1,np.minimum(t*20,(1-t)*20))).astype("<i2").tobytes()
        for _ in range(seconds):f.writeframes(tone)

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--long",action="store_true");args=parser.parse_args()
    out=Path("verification-j").resolve();out.mkdir(exist_ok=True)
    root=out/"cinema-study";film,rev=create_demo(root,seconds=1)
    before=file_sha(root/"project.json");c=Cinema(root)
    for name,i in [("globe",0),("globe-end",23),("relief",24),("archive",71),("plate",72)]:
        still(c,i,"draft",out/f"cinema-{name}.png")
    portrait=out/"portrait-study";pf,pr=create_demo(portrait,seconds=2,portrait=True)
    for style in ["document-stack","photo-frame","timeline","engraved-route"]:
        pf.chapters[1].shots[0].archive_style=style;pf.chapters[1].shots[0].overlay_motion_blur=0
        still(Cinema(portrait,pf),120,"draft",out/f"portrait-{style}.png",transparent=True)
    # Frozen workload: render actual PNG including land sampling, grid and labels.
    for i in [0,5]:render_frame(c.compile(i,"draft")[0])
    times=[]
    for i in range(12):
        start=time.perf_counter();render_frame(c.compile(i,"draft")[0]);times.append((time.perf_counter()-start)*1000)
    bench={"platform":platform.platform(),"python":sys.version,"profile":"draft","dimensions":[960,540],"frames":list(range(12)),
           "warmup_frames":[0,5],"samples_ms":times,"p50_ms":float(np.median(times)),"p95_ms":float(np.percentile(times,95)),
           "qualification":"12 actual globe PNG renders; no comparative SOTA claim"}
    # Short real 4K CPU movie, exact frame count and bounded raster/work budgets.
    film.chapters[0].shots[0].frames=2;film.chapters[0].shots[0].camera.keys=film.chapters[0].shots[0].camera.keys[:1]
    film.settings.frames=74;film,rev=CinemaStore(root).save(film,rev)
    four=compose(root,out/"four-k","4k",shot="earth",cache_mib=256,resume=True)
    assert (four["width"],four["height"],four["frames"])==(3840,2160,2)
    assert peak_rss()<1024*1024*1024,"4K Python process exceeded 1 GiB acceptance cap"
    assert file_sha(root/"project.json")==before
    evidence={"benchmark":bench,"four_k":{"width":four["width"],"height":four["height"],"frames":four["frames"],"mp4_sha256":four["files"]["film.mp4"]},
              "peak_python_process_rss_bytes":peak_rss(),"memory_scope":"Python process peak, not FFmpeg child RSS; 1 GiB gate",
              "long":None}
    if args.long:
        longroot=out/"long-study";lf,lr=create_demo(longroot,seconds=45)
        # 4 x 45 s, 24 fps. Most frames are intentionally static to test
        # long composition and precise media timing rather than stress
        # hundreds of continuously rotating 4K frames.
        audio(longroot/"test-tone.wav",180);lf.narration="test-tone.wav"
        lf,lr=CinemaStore(longroot).save(lf,lr);lc=Cinema(longroot)
        cancel=Cancellation()
        def stop(done,total):
            if done>=120:cancel.cancel()
        try:
            compose(longroot,out/"long-movie","low",resume=True,cache_mib=512,cancel=cancel,progress=stop)
            raise AssertionError("expected interrupted long movie")
        except Cancelled:pass
        assert not (out/"long-movie").exists()
        result=compose(longroot,out/"long-movie","low",resume=True,cache_mib=512)
        assert result["frames"]==4320 and result["fps"]==24 and result["audio"]
        assert result["shots"][0]["chunks"][0]["reused"]
        assert compose(longroot,out/"long-movie","low",resume=True)==result
        checks=[fidelity(lc,out/"long-movie/film.mp4",i,"low") for i in [0,1080,2160,3240]]
        evidence["long"]={"frames":result["frames"],"seconds":180,"audio":result["audio"],"chapters":2,"shots":4,
             "resumed_after_first_chunk":True,"mp4_sha256":result["files"]["film.mp4"],"fidelity":checks,
             "elapsed_seconds":result["elapsed_seconds"],"workload":"mostly static long composition with animated archive opening"}
    (out/"cinema-evidence.json").write_bytes(canonical(evidence));print(json.dumps(evidence,ensure_ascii=True))
if __name__=="__main__":main()
