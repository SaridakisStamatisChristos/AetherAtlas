"""Consumer-specific documents, not modifications to consumer source trees."""
from __future__ import annotations
from pathlib import Path
from fractions import Fraction
import hashlib,html,json,os,shutil,tempfile
from .contract import load,frame_alignment,digest,fail,ExchangeError

PINS={
 "aetherpaper":{"repo":"SaridakisStamatisChristos/AetherPaper","sha":"ec96959c925549b0248fc68856de1f306a54d320","mode":"image-layer"},
 "aethermotion":{"repo":"SaridakisStamatisChristos/AetherMotionStudio","sha":"11125c86ca47279a6baa4b7a09fdda97dd3aab6a","mode":"local-media-import"},
 "docuframe":{"repo":"moiensaboohi/docuframe","sha":"b984cd46c5d2c8f5e72e4395c2e106ddcab65952","mode":"photo-beat"},
 "aetherscholar":{"repo":"SaridakisStamatisChristos/Aetherscholar-","sha":"7a8196222d0ebae08c52a6dbbe826f846f225cf8","mode":"markdown-document"},
 "hyperframes":{"repo":"SaridakisStamatisChristos/AetherRendering","sha":"1547bf5f689140ea0c1ea642a9991d5afcb3e551","mode":"standalone-media-composition","version":"0.9.37"},
 "aetherrendering":{"repo":"SaridakisStamatisChristos/AetherRendering","sha":"1547bf5f689140ea0c1ea642a9991d5afcb3e551","mode":"assets-only"},
 "aethercartoon":{"repo":"SaridakisStamatisChristos/AetherCartoonStudio","sha":"573f37a71fc97befc45854223a56ce2272ba121a","mode":"assets-only"}
}

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")

def copy(path,destination,expected):
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(path,destination)
    if digest(destination)!=expected or digest(path)!=expected:fail("bundle changed during adapter copy")

def slug(b):return "atlas-"+hashlib.sha256(json.dumps(b.manifest,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:20]

def short_text(s):
    # Prevent control characters and newlines from becoming markup.
    return " ".join(s.split())

def markdown_text(s):
    # Plain text in Markdown/HTML: prevent imported titles from inserting tags.
    return html.escape(short_text(s),quote=False).replace("[","&#91;").replace("]","&#93;").replace("!","&#33;")

def reference(b,caption):
    m=b.manifest;ident=slug(b)
    text=f"# {markdown_text(m['title'])}\n\nFigure {ident}. {markdown_text(caption)}\n\n![Map figure](figure.png)\n\n"
    if m["kind"]=="clip":text+="Animated figure: [Original verified clip](atlas/clip.mp4), "+str(m["frames"])+" frames at "+str(b.fps)+" fps.\n\n"
    text+=f"Qualification: {markdown_text(m['qualification'])}\n\nSource frame: {m['source_frame']}; {m['width']} × {m['height']} pixels.\n\n"
    text+=f"Atlas producer SHA-256: `{m['producer_sha256']}`\n\n## Source bibliography\n\n"
    for s in m["sources"]:
        text+=f"- **{markdown_text(s['id'])}** — {markdown_text(s['title'])}. Rights: {markdown_text(s['rights'])}. Locator: {markdown_text(s['locator'])}.\n"
    return text

def adapt(bundle,target,destination,*,fps=None,caption=None):
    if target not in PINS:fail("unknown consumer adapter")
    b=load(bundle);m=b.manifest
    rate=Fraction(fps) if fps is not None else b.fps
    if rate.denominator!=1:fail("adapter requires integer target fps")
    rate=int(rate)
    # Native AetherMotionStudio's fixed timeline is independent of plate hold.
    if target=="aethermotion" and fps is None:rate=30
    time=frame_alignment(b,rate)
    if target in ("aetherpaper","aethermotion","docuframe") and m["kind"]!="plate":
        fail(target+" accepts a still plate in this adapter; use standalone media assets for clips")
    if target=="docuframe" and m["alpha"]:
        fail("DocuFrame prepares JPEG; export an opaque Atlas plate explicitly")
    if target=="docuframe" and b.duration<2:
        fail("DocuFrame photo beat requires at least two seconds")
    if target=="aetherpaper" and (not 1<=rate<=60 or min(m["width"],m["height"])<64 or max(m["width"],m["height"])>4096 or m["width"]%2 or m["height"]%2 or b.duration>600):
        fail("plate outside pinned AetherPaper canvas/timing contract")
    if target=="aethermotion" and (rate!=30 or m["width"]*m["height"]*4>64*1024*1024 or m["files"]["plate.png"]["bytes"]>32*1024*1024):
        fail("plate outside pinned AetherMotionStudio media/30fps contract")
    if target=="hyperframes" and not 1<=rate<=60:
        fail("HyperFrames target fps outside 1–60")
    cap=short_text(caption or m["title"])
    if not cap or len(cap)>500:fail("caption must be 1–500 characters")
    dest=Path(destination).resolve()
    if dest.exists():fail("adapter destination exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-adapter-",dir=dest.parent))
    ident=slug(b);credit=b.source_line()
    try:
        # Keep the original bundle byte-for-byte, independent of consumer derivatives.
        for name,rec in m["files"].items():copy(b.root/name,stage/"atlas"/name,rec["sha256"])
        copy(b.root/"exchange.json",stage/"atlas"/"exchange.json",digest(b.root/"exchange.json"))
        if target=="aetherpaper":
            copy(b.poster,stage/"figure.png",m["files"][m["poster"]]["sha256"])
            write(stage/"project.json",{"version":"0.1","title":m["title"],"canvas":{"width":m["width"],"height":m["height"],"fps":rate},
                "scenes":[{"id":ident,"duration":float(b.duration),"background":"#F5EAD6","layers":[{"type":"image","x":0,"y":0,"width":1,"height":1,"src":"figure.png"}]}]})
            note="Run aetherpaper validate project.json, then aetherpaper snapshot project.json --at 0 --out preview.png."
        elif target=="aethermotion":
            copy(b.poster,stage/"figure.png",m["files"][m["poster"]]["sha256"])
            # No shell string and no mutation of the engine: a human may
            # explicitly invoke the native importer against their own checkout.
            rights="; ".join(sorted(set(short_text(s["rights"]) for s in m["sources"])))
            locator="; ".join(short_text(s["locator"]) for s in m["sources"])
            # Native provenance uses UTF-16 lengths and excludes invisible controls.
            # Never truncate or imply a new licence; reference the preserved records.
            def fits(value,limit):
                return len(value.encode("utf-16-le"))//2<=limit and not any(ord(c)<32 or 127<=ord(c)<=159 or ord(c) in (0x2028,0x2029,0xfeff) or 0x200b<=ord(c)<=0x200f or 0x202a<=ord(c)<=0x202e or 0x2066<=ord(c)<=0x2069 for c in value)
            if not fits(rights,80):rights="Multiple declared rights; see ATTRIBUTION.md"
            if not fits(locator,300):locator="AetherAtlas "+ident+"; complete locators in ATTRIBUTION.md"
            if not fits(credit,200):credit="AetherAtlas "+ident+"; full credits in ATTRIBUTION.md"
            write(stage/"media-import.json",{"id":ident,"file":"figure.png","licence":rights,"source":locator,"attribution":credit,
                "composition":{"version":"compose-v2","region":"full","font":"merriweather","theme":"paper-v1","items":[{"id":"atlas-map","type":"image","box":[0,0,1,1],"media":ident,"alt":cap,"fit":"contain"}]}})
            note="Use pinned scripts/media-import.mjs add with the exact fields in media-import.json, then its native verify command. Still media only; no native video timeline import."
        elif target=="docuframe":
            copy(b.poster,stage/"assets/photos/figure.png",m["files"][m["poster"]]["sha256"])
            write(stage/"photos.json",{"grade":"natural","photos":[{"id":"P01","file":"figure.png","kind":"photo","what":cap,"source":credit,"licence":"See atlas/exchange.json source records"}]})
            write(stage/"film.json",{"style":"studio-light","format":"16:9" if m["width"]>=m["height"] else "9:16","lang":"en","fps":rate,"pullback":False,
                "beats":[{"t":0,"scene":"photo","photo":"P01","label":cap,"source":credit}]})
            # Explicitly authored silent visual beat, not fake word alignment.
            write(stage/"audio/timing.json",{"total_duration":float(b.duration),"segments":[],"lang":"en","qualification":"Silent visual beat; no spoken timing inferred"})
            write(stage/"script.json",{"title":m["title"],"lang":"en","takes":[]})
            write(stage/"facts.json",{"facts":[]})
            note="Silent local photo beat. Run pinned docuframe assets --project . and docuframe render --project . --no-audio; no archive fetch, narration or authenticity claim. JPEG preparation is an explicit derivative."
        elif target=="aetherscholar":
            copy(b.poster,stage/"figure.png",m["files"][m["poster"]]["sha256"])
            (stage/"figure.md").write_text(reference(b,cap),encoding="utf-8")
            # This is an Atlas figure record, not an invented academic paper.
            write(stage/"works.json",[{"provider":"atlas","external_id":ident,"title":m["title"]+" (Atlas figure)","abstract":m["qualification"],"authors":[]}])
            note="Import works.json with pinned aetherscholar import; attach figure.md using document WORK_ID figure.md. Figure remains a linked file, not a native image database object."
        elif target=="hyperframes":
            # Use explicit local media element and frame-derived decimal
            # duration; no remote script/CDN, no automatic FPS conversion.
            name=m["media"];copy(b.media,stage/name,m["files"][name]["sha256"])
            duration=f"{float(b.duration):.12f}".rstrip("0").rstrip(".")
            tag=(f'<video id="atlas-media" class="clip" src="{name}" data-start="0" data-duration="{duration}" data-track-index="1" data-volume="1" playsinline></video>' if m["kind"]=="clip" else
                 f'<img id="atlas-media" class="clip" src="{name}" data-start="0" data-duration="{duration}" data-track-index="1" alt="{html.escape(cap,quote=True)}">')
            # HyperFrames expects a seekable GSAP timeline; the local
            # package must be supplied by the user or pinned CI setup.
            raw=f'''<!doctype html><html><head><meta charset="utf-8"><style>html,body{{margin:0;width:100%;height:100%;background:#142b3a}}#root{{position:relative;width:{m["width"]}px;height:{m["height"]}px;overflow:hidden}}#atlas-media{{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}}#credit{{position:absolute;bottom:0;left:0;right:0;background:#142b3a;color:#fff;padding:6px;font:12px sans-serif}}</style></head><body><div id="root" data-composition-id="{ident}" data-start="0" data-duration="{duration}" data-width="{m["width"]}" data-height="{m["height"]}" data-fps="{rate}">{tag}<div id="credit">{html.escape(credit)}</div></div><script src="assets/vendor/gsap.min.js"></script><script>window.__timelines=window.__timelines||{{}};const tl=gsap.timeline({{paused:true}});tl.to({{}},{{duration:{duration}}});window.__timelines["{ident}"]=tl;</script></body></html>'''
            (stage/"index.html").write_text(raw,encoding="utf-8")
            note="Standalone HyperFrames composition, not native AetherRendering scene JSON. Supply pinned local GSAP 3.14.2 at assets/vendor/gsap.min.js; use HyperFrames 0.9.37 lint/render."
        else:note="Portable assets only. Pinned native consumer has no verified compatible media ingress; no integration claim."
        (stage/"ATTRIBUTION.md").write_text(reference(b,cap).replace("![Map figure](figure.png)","Original media: atlas/"+m["media"]),encoding="utf-8")
        manifest={"schema_version":1,"adapter":target,"consumer":PINS[target],"input_sha256":digest(b.root/"exchange.json"),"timeline":time,
                  "alpha":m["alpha"],"source_ids":m["source_ids"],"qualification":m["qualification"],"note":note,
                  "files":{str(p.relative_to(stage)).replace(os.sep,"/"):digest(p) for p in sorted(stage.rglob("*")) if p.is_file()}}
        write(stage/"adapter.json",manifest)
        if dest.exists():fail("adapter destination appeared during publish")
        os.rename(stage,dest);return manifest
    finally:
        if stage.exists():shutil.rmtree(stage)
