"""Optional CPU Kokoro narration, explicitly installed local model only."""
from __future__ import annotations
from pathlib import Path
from typing import Literal
import importlib.metadata
import math,os,shutil,tempfile,wave
import numpy as np
from pydantic import Field,model_validator
from .project import StrictModel,fail,canonical,sha,file_sha,atomic_write,local_path,read_json
from .script_plan import read_script,lint
from .video import srt_stamp

RATE=24000
VOICES={"en-us":{"af_heart","af_bella","af_nova","am_adam","am_michael"},"en-gb":{"bf_emma","bm_george"}}
MAX_MODEL=512*1024*1024
MAX_VOICES=128*1024*1024
VERSION="0.6.1"

class Asset(StrictModel):
    path:str
    sha256:str=Field(pattern=r"^[a-f0-9]{64}$")
    bytes:int=Field(gt=0,le=MAX_MODEL)
    source:str=Field(min_length=1,max_length=1000)
    license:str=Field(min_length=1,max_length=500)

class VoiceLock(StrictModel):
    schema_version:Literal[1]=1
    backend:Literal["kokoro-onnx"]="kokoro-onnx"
    backend_version:Literal["0.6.1"]="0.6.1"
    model:Asset
    voices:Asset
    language:Literal["en-us","en-gb"]
    voice:str
    @model_validator(mode="after")
    def valid(self):
        if self.voice not in VOICES[self.language]:fail("voice/language pair not allowlisted")
        if self.model.path==self.voices.path or self.voices.bytes>MAX_VOICES:fail("invalid voice assets")
        if not self.model.source.strip() or not self.model.license.strip() or not self.voices.source.strip() or not self.voices.license.strip():fail("voice asset source/license declaration required")
        return self

def make_lock(root,*,model,voices,language,voice,model_source,model_license,voices_source,voices_license):
    root=Path(root).resolve()
    def asset(name,source,license,cap):
        p=local_path(root,name)
        if p.stat().st_size>cap:fail("voice asset size cap")
        return {"path":name,"sha256":file_sha(p),"bytes":p.stat().st_size,"source":source,"license":license}
    lock=VoiceLock(model=asset(model,model_source,model_license,MAX_MODEL),voices=asset(voices,voices_source,voices_license,MAX_VOICES),language=language,voice=voice)
    return lock

def verify_lock(path):
    path=Path(path).resolve()
    lock=VoiceLock.model_validate(read_json(path))
    paths=[]
    for a in (lock.model,lock.voices):
        p=local_path(path.parent,a.path)
        if p.stat().st_size!=a.bytes or file_sha(p)!=a.sha256:fail("voice asset checksum mismatch: "+a.path)
        paths.append(p)
    return lock,paths

def engine(lock,paths):
    try:
        version=importlib.metadata.version("kokoro-onnx")
        if version!=lock.backend_version:fail("install exact optional kokoro-onnx=="+lock.backend_version)
        import onnxruntime as rt
        from kokoro_onnx import Kokoro
    except (ImportError,importlib.metadata.PackageNotFoundError) as e:
        fail("local voice unavailable; explicitly install aetheratlas[voice] and the declared model/voice files")
    options=rt.SessionOptions()
    options.intra_op_num_threads=2
    options.inter_op_num_threads=1
    session=rt.InferenceSession(str(paths[0]),sess_options=options,providers=["CPUExecutionProvider"])
    if session.get_providers()!=["CPUExecutionProvider"]:fail("narration requires local CPU provider")
    k=Kokoro.from_session(session,str(paths[1]))
    if lock.voice not in k.get_voices():fail("declared voice is missing in verified voice pack")
    def generate(text):
        audio,sr=k.create(text,voice=lock.voice,speed=1.,lang=lock.language)
        return audio,sr
    return generate

def schedule(script,generate):
    """Measured phrase timing, exact integer samples per declared frame.

    Never cut an overlong line, silently increase speed or fabricate words.
    No word-level forced alignment claim; caption intervals cover phrases.
    """
    if RATE%script.fps:fail("sample rate is not integral per frame")
    spf=RATE//script.fps
    total=script.frames*spf
    if total>RATE*1800:fail("voice output exceeds 30 minute cap")
    audio=np.zeros(total,dtype="<i2");rows=[];captions=[]
    for b in script.beats:
        start,end=b.start_frame*spf,b.end_frame*spf
        text=b.narration.strip()
        if not text:
            rows.append({"beat":b.id,"start_frame":b.start_frame,"end_frame":b.end_frame,"speech_samples":0,"speech_end_frame":b.start_frame,"text":""})
            continue
        raw,sr=generate(text)
        raw=np.asarray(raw,dtype=np.float64)
        if sr!=RATE or raw.ndim!=1 or not 1<=len(raw)<=RATE*180 or not np.isfinite(raw).all():fail("invalid measured narration output")
        if len(raw)>end-start:fail("narration exceeds authored beat "+b.id+"; lengthen beat, do not truncate")
        peak=float(np.max(np.abs(raw)))
        if peak<1e-5 or peak>1.0001:fail("silent or clipped narration for "+b.id)
        pcm=np.rint(np.clip(raw,-1,1)*32767).astype("<i2")
        audio[start:start+len(pcm)]=pcm
        speech_end=b.start_frame+math.ceil(len(pcm)/spf)
        rows.append({"beat":b.id,"start_frame":b.start_frame,"end_frame":b.end_frame,"speech_samples":len(pcm),
                     "speech_end_frame":speech_end,"text":text,"peak":peak})
        safe=" ".join(text.split())
        captions.append(f"{len(captions)+1}\n{srt_stamp(b.start_frame,script.fps)} --> {srt_stamp(speech_end,script.fps)}\n{safe}\n")
    return audio,rows,"\n".join(captions)

def render(workspace,script,lock_path,destination):
    evidence=lint(workspace,script);lock,paths=verify_lock(lock_path)
    dest=Path(destination).resolve()
    if dest.exists():fail("narration output exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-voice-",dir=dest.parent))
    try:
        generate=engine(lock,paths)
        samples,rows,captions=schedule(script,generate)
        # Recheck immutable model/voice snapshots before publishing.
        verify_lock(lock_path)
        with wave.open(str(stage/"narration.wav"),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(samples.tobytes())
        atomic_write(stage/"captions.srt",captions.encode("utf-8"))
        atomic_write(stage/"voice-lock.json",canonical(lock))
        result={"schema_version":1,"script_sha256":evidence["script_sha256"],"workspace_sha256":evidence["workspace_sha256"],
            "backend":lock.backend,"backend_version":lock.backend_version,"provider":"CPUExecutionProvider","voice":lock.voice,"language":lock.language,
            "model_sha256":lock.model.sha256,"voices_sha256":lock.voices.sha256,"sample_rate":RATE,"channels":1,"samples":len(samples),
            "fps":script.fps,"frames":script.frames,"beats":rows,"qualification":"Measured phrase-level synthetic voice; no word-level alignment. Asset licenses are declared, not independently cleared.",
            "files":{n:file_sha(stage/n) for n in ("narration.wav","captions.srt","voice-lock.json")}}
        atomic_write(stage/"manifest.json",canonical(result))
        if dest.exists():fail("narration destination appeared during publish")
        os.rename(stage,dest);return result
    finally:
        if stage.exists():shutil.rmtree(stage)

def configure(sub):
    p=sub.add_parser("narration",help="optional local CPU narration; no downloads or cloud fallback")
    cmds=p.add_subparsers(dest="narration_command",required=True)
    q=cmds.add_parser("lock");q.add_argument("root",type=Path);q.add_argument("--out",type=Path,required=True)
    for k in ("model","voices","language","voice","model-source","model-license","voices-source","voices-license"):q.add_argument("--"+k,required=True)
    q=cmds.add_parser("verify");q.add_argument("lock",type=Path)
    q=cmds.add_parser("render");q.add_argument("workspace");q.add_argument("script",type=Path);q.add_argument("lock",type=Path);q.add_argument("--out",type=Path,required=True)
def execute(a):
    if a.narration_command=="lock":
        if a.out.resolve().parent!=a.root.resolve():fail("voice lock must be written in asset root")
        lock=make_lock(a.root,model=a.model,voices=a.voices,language=a.language,voice=a.voice,model_source=a.model_source,model_license=a.model_license,voices_source=a.voices_source,voices_license=a.voices_license)
        atomic_write(a.out,canonical(lock),overwrite=False);return lock.model_dump(mode="json")
    if a.narration_command=="verify":return verify_lock(a.lock)[0].model_dump(mode="json")
    return render(a.workspace,read_script(read_json(a.script)),a.lock,a.out)
