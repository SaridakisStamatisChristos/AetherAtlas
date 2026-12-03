"""Bounded plain-text SubRip import to exact integer-frame caption overlays."""
import re
from .project import Project, Overlay, fail

TIMING=re.compile(r"(\d{2}):([0-5]\d):([0-5]\d),(\d{3}) --> (\d{2}):([0-5]\d):([0-5]\d),(\d{3})")
MAX_SRT=1024*1024

def import_captions(project:Project,raw:bytes,source_id:str,*,replace:bool=False)->Project:
    if not isinstance(raw,bytes) or len(raw)>MAX_SRT:
        fail("SRT must be UTF-8 and at most 1 MiB")
    if type(replace) is not bool or not any(s.id==source_id for s in project.sources):
        fail("SRT requires an existing source and explicit replace flag")
    try:
        text=raw.decode("utf-8-sig").replace("\r\n","\n").replace("\r","\n").strip()
    except UnicodeError:
        fail("SRT must be valid UTF-8")
    if not text:
        fail("SRT contains no captions")
    result=project.model_copy(deep=True)
    if any(o.type=="caption" for s in result.scenes for o in s.overlays):
        if not replace:
            fail("captions already exist; explicitly replace them")
        for s in result.scenes:
            s.overlays=[o for o in s.overlays if o.type!="caption"]
    fps=project.settings.fps
    previous=0
    count=0
    def millis(v):
        h,m,s,ms=map(int,v)
        return (3600*h+60*m+s)*1000+ms
    for i,block in enumerate(re.split(r"\n[ \t]*\n",text),1):
        lines=block.split("\n")
        if len(lines)<3 or not lines[0].isdigit() or int(lines[0])!=i:
            fail(f"SRT cue {i}: expected sequential number, timing and text")
        match=TIMING.fullmatch(lines[1].strip())
        if not match:
            fail(f"SRT cue {i}: invalid timing")
        a,b=millis(match.groups()[:4]),millis(match.groups()[4:])
        if a<previous or b<=a or b> (project.settings.frames*1000+fps//2)//fps:
            fail(f"SRT cue {i}: overlap, empty interval or beyond film duration")
        previous=b
        # Round to nearest frame, ties upward; inverse of millisecond-rounded
        # export for every supported integer fps. Never silently drop a cue.
        start,end=(a*fps+500)//1000,(b*fps+500)//1000
        if not 0<=start<end<=project.settings.frames:
            fail(f"SRT cue {i}: no representable frame interval")
        value=" ".join(" ".join(lines[2:]).split())
        if not value or len(value)>350:
            fail(f"SRT cue {i}: text must contain 1–350 characters")
        for scene in result.scenes:
            lo,hi=max(start,scene.start_frame),min(end,scene.end_frame)
            if lo>=hi:
                continue
            id=f"srt-{i}"
            if any(o.id==id for o in scene.overlays):
                fail(f"SRT overlay ID collision: {id}")
            scene.overlays.append(Overlay(id=id,type="caption",text=value,start_frame=lo,end_frame=hi,source_ids=[source_id]))
            count+=1
            if count>10000:
                fail("SRT expanded cue limit exceeded")
    return Project.model_validate(result.model_dump(mode="json"))
