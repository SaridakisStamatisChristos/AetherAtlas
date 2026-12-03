"""Untrusted declarative documentary drafts; no eval, auto citations or network.

The script is a sequence of authored still-map or cinematic beats. Every
source, frame and requested visible feature is resolved against the actual
immutable workspace before rendering. Narration text is an authored draft,
not evidence that its assertions are true.
"""
from __future__ import annotations
from pathlib import Path
from typing import Literal
import os,shutil,tempfile
from pydantic import Field,model_validator
from .project import StrictModel,Slug,fail,canonical,sha,read_json,atomic_write,file_sha
from .scene import Atlas
from .cinematic import Cinema
from .exchange import plate

class Beat(StrictModel):
    id:Slug
    start_frame:int=Field(ge=0,le=54000)
    end_frame:int=Field(gt=0,le=54000)
    source_frame:int=Field(ge=0,le=53999)
    caption:str=Field(min_length=1,max_length=500)
    narration:str=Field(max_length=2000)
    source_ids:list[Slug]=Field(min_length=1,max_length=100)
    feature_ids:list[Slug]=Field(default_factory=list,max_length=100)
    year:int|None=None
    status:Literal["documented","approximate","disputed","illustrative","unknown"]
    @model_validator(mode="after")
    def valid(self):
        if self.end_frame<=self.start_frame:fail("beat interval must be positive")
        if not self.caption.strip() or len(set(self.source_ids))!=len(self.source_ids) or len(set(self.feature_ids))!=len(self.feature_ids):fail("invalid beat caption or duplicate IDs")
        if self.status=="documented" and not self.narration.strip():fail("documented beat requires authored narration text")
        return self

class Script(StrictModel):
    schema_version:Literal[1]=1
    id:Slug
    title:str=Field(min_length=1,max_length=160)
    kind:Literal["map","cinematic"]="map"
    fps:Literal[24,25,30]
    frames:int=Field(ge=1,le=54000)
    chronology:Literal["forward","editorial"]="editorial"
    profile:Literal["low","draft","hd"]="draft"
    beats:list[Beat]=Field(min_length=1,max_length=200)
    @model_validator(mode="after")
    def valid(self):
        if len({b.id for b in self.beats})!=len(self.beats):fail("duplicate beat ID")
        cursor=0;last=None
        for b in self.beats:
            if b.start_frame!=cursor:fail("beats must partition output without gaps/overlap")
            cursor=b.end_frame
            if self.chronology=="forward":
                if b.year is None:fail("forward chronology needs explicit years")
                if last is not None and b.year<last:fail("forward chronology regresses")
                last=b.year
        if cursor!=self.frames:fail("beat coverage differs from output frame count")
        return self

def read_script(value):
    # Explicit migration of v0, which used 'shots' for the same beat shape.
    # No guessing of seconds, sources, time intervals or omitted status.
    if isinstance(value,dict) and value.get("schema_version")==0:
        if "beats" in value or "shots" not in value:fail("ambiguous legacy script")
        value={**value,"schema_version":1,"beats":value["shots"]}
        del value["shots"]
    return Script.model_validate(value)

def lint(workspace,script):
    s=script if isinstance(script,Script) else read_script(script)
    engine=Atlas(workspace) if s.kind=="map" else Cinema(workspace)
    settings=engine.project.settings if s.kind=="map" else engine.film.settings
    if settings.fps!=s.fps:fail("script FPS must equal workspace FPS")
    report=[];warnings=[]
    for b in s.beats:
        if b.source_frame>=settings.frames:fail("beat "+b.id+" references unknown source frame")
        if not set(b.source_ids)<=set(engine.sources):fail("beat "+b.id+" references unknown source")
        if s.kind=="map":
            c=engine.compile(b.source_frame,s.profile);m=c.metadata
            visible={p.feature for p in c.picks}
            if not set(b.feature_ids)<=visible:fail("beat "+b.id+" references unknown or invisible feature")
            if b.year is not None and b.year!=m["year"]:fail("beat "+b.id+" year disagrees with actual evaluated map")
            # Modern basemap source alone is not historical evidence.
            if b.status=="documented" and any(v in {"approximate","disputed","illustrative","unknown"} for v in m["statuses"]):
                fail("beat "+b.id+" promotes qualified geography to documented")
        else:
            _,m=engine.compile(b.source_frame,s.profile)
            if b.feature_ids or b.year is not None:fail("cinematic shot has no validated feature/year lookup")
            if b.status=="documented":fail("cinematic editorial scene cannot be labelled documented by this DSL")
        if not set(b.source_ids)<=set(m["source_ids"]):fail("beat "+b.id+" source is not active in rendered frame")
        if not b.narration.strip():warnings.append({"beat":b.id,"warning":"No narration supplied; visual-only beat"})
        report.append({"id":b.id,"start_frame":b.start_frame,"end_frame":b.end_frame,"source_frame":b.source_frame,"source_ids":b.source_ids,
                       "feature_ids":b.feature_ids,"year":b.year,"status":b.status,"actual_sources":m["source_ids"]})
    return {"schema_version":1,"script_sha256":sha(canonical(s)),"workspace_sha256":engine.project_hash if s.kind=="map" else engine.hash,
            "frames":s.frames,"fps":s.fps,"beats":report,"warnings":warnings,
            "qualification":"Validated timeline and source links; narration remains an untrusted authored draft, not factual verification."}

def batch(workspace,script,destination):
    s=script if isinstance(script,Script) else read_script(script)
    evidence=lint(workspace,s)
    dest=Path(destination).resolve()
    if dest.exists():fail("script output exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-script-",dir=dest.parent))
    try:
        records=[]
        for i,b in enumerate(s.beats):
            folder=stage/f"beat-{i:03d}"
            m=plate(workspace,folder,frame=b.source_frame,profile=s.profile,cinematic=s.kind=="cinematic",hold_frames=b.end_frame-b.start_frame)
            if m["producer_sha256"]!=evidence["workspace_sha256"]:fail("workspace changed during script batch")
            records.append({"id":b.id,"bundle":folder.name,"start_frame":b.start_frame,"end_frame":b.end_frame,
                            "manifest_sha256":file_sha(folder/"exchange.json"),"caption":b.caption,"narration":b.narration,"status":b.status,"source_ids":b.source_ids})
        atomic_write(stage/"script.json",canonical(s))
        result={**evidence,"bundles":records}
        atomic_write(stage/"manifest.json",canonical(result))
        if dest.exists():fail("script destination appeared during publish")
        os.rename(stage,dest);return result
    finally:
        if stage.exists():shutil.rmtree(stage)

def movie(workspace,script,destination,*,profile=None,narration=None,resume=False):
    """Compile authored still map beats using the same verified movie engine."""
    from .cinematic import Film,Cinema
    from .cinema_movie import compose
    from .project import local_path
    import wave
    s=script if isinstance(script,Script) else read_script(script)
    evidence=lint(workspace,s)
    if s.kind!="map":fail("script movie currently supports existing map plates; cinematic drafts export plate bundles")
    a=Atlas(workspace)
    if a.project_hash!=evidence["workspace_sha256"]:fail("workspace changed after lint")
    if len(s.beats)>100:fail("movie chapter shot cap; split script into sections")
    settings=a.project.settings.model_dump(mode="json");settings["frames"]=s.frames
    if narration is not None:
        p=local_path(a.root,narration)
        if p.suffix.lower()!=".wav":fail("script narration must be measured PCM WAV from local narration")
        try:
            with wave.open(str(p),"rb") as f:
                if f.getframerate()!=24000 or f.getnchannels()!=1 or f.getsampwidth()!=2 or f.getnframes()!=s.frames*(24000//s.fps):
                    fail("narration WAV does not match exact authored beat timeline")
        except (wave.Error,EOFError) as e:fail("invalid narration WAV")
    shots=[]
    for b in s.beats:
        if len(b.caption)>120:fail("movie shot caption exceeds 120 characters; shorten authored caption")
        shots.append({"id":b.id,"title":b.caption,"subtitle":"Authored draft · "+b.status,
            "frames":b.end_frame-b.start_frame,"kind":"plate","plate_frame":b.source_frame,
            "camera":{"keys":[{"frame":0,"longitude":0.,"latitude":0.,"zoom":1.}]},
            "sources":sorted(a.sources)})
    film=Film.model_validate({"id":s.id,"title":s.title,"qualification":"Source-linked authored draft; statements are not independently fact-checked.",
         "settings":settings,"sources":[x.model_dump(mode="json") for x in a.sources.values()],
         "chapters":[{"id":"documentary","title":s.title[:120],"shots":shots}],"narration":narration})
    cinema=Cinema(a.root,film)
    if cinema.atlas.project_hash!=a.project_hash:fail("source map changed during documentary compilation")
    return compose(cinema,destination,profile or s.profile,resume=resume)

def configure(sub):
    p=sub.add_parser("script",help="validate and batch-render authored documentary beats")
    cmds=p.add_subparsers(dest="script_command",required=True)
    for name in ("lint","batch","migrate","movie"):
        q=cmds.add_parser(name);q.add_argument("script",type=Path)
        if name!="migrate":q.add_argument("workspace")
        if name!="lint":q.add_argument("--out",type=Path,required=True)
        if name=="movie":
            q.add_argument("--profile",choices=["low","draft","hd","4k"]);q.add_argument("--narration");q.add_argument("--resume",action="store_true")
def execute(a):
    s=read_script(read_json(a.script))
    if a.script_command=="migrate":
        atomic_write(a.out,canonical(s),overwrite=False);return {"script_sha256":sha(canonical(s))}
    if a.script_command=="movie":return movie(a.workspace,s,a.out,profile=a.profile,narration=a.narration,resume=a.resume)
    return lint(a.workspace,s) if a.script_command=="lint" else batch(a.workspace,s,a.out)
