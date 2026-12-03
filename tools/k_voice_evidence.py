"""Actual local English speech proof; acquisition is an explicit CI setup phase."""
from pathlib import Path
import json,sys,wave,os
import numpy as np
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.script_plan import read_script,movie
from aetheratlas.local_narration import make_lock,render,verify_lock
from aetheratlas.project import canonical,file_sha

def main():
    assets=Path(sys.argv[1]).resolve();out=Path("verification-k").resolve();out.mkdir(exist_ok=True)
    root=create_example(out/"voice-workspace",seconds=1)
    source=Atlas(root).compile(0,"draft").metadata["source_ids"][0]
    # The fixture describes its own visual, not external facts.
    script=read_script({"id":"voice-demo","title":"A local map study","fps":24,"frames":144,
        "beats":[{"id":"a","start_frame":0,"end_frame":96,"source_frame":0,"caption":"A map study",
                  "narration":"This is a local map study.","source_ids":[source],"status":"illustrative"},
                 {"id":"b","start_frame":96,"end_frame":144,"source_frame":0,"caption":"Source attribution",
                  "narration":"","source_ids":[source],"status":"illustrative"}]})
    base="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    lock=make_lock(assets,model="kokoro-v1.0.int8.onnx",voices="voices-v1.0.bin",language="en-us",voice="af_heart",
        model_source=base+"kokoro-v1.0.int8.onnx",model_license="Apache-2.0 model weights, as declared by upstream Kokoro model card",
        voices_source=base+"voices-v1.0.bin",voices_license="Upstream Kokoro voice pack; Apache-2.0 declaration")
    lock_path=assets/"voice-lock.json";lock_path.write_bytes(canonical(lock))
    # Python-level outbound connection/DNS denial after explicit setup.
    def deny(event,args):
        if event in ("socket.connect","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr"):
            raise RuntimeError("network forbidden during local voice proof")
    sys.addaudithook(deny)
    result=render(root,script,lock_path,root/"voice")
    wav=root/"voice/narration.wav"
    with wave.open(str(wav),"rb") as f:
        assert f.getframerate()==24000 and f.getnframes()==144000 and f.getnchannels()==1
        samples=np.frombuffer(f.readframes(f.getnframes()),dtype="<i2")
    n=result["beats"][0]["speech_samples"]
    assert 0<n<=96000 and np.max(np.abs(samples[:n].astype(np.int32)))>100 and not samples[n:].any()
    assert result["beats"][0]["speech_end_frame"]==(n+999)//1000
    assert result["beats"][1]["speech_samples"]==0
    v=movie(root,script,out/"voice-film",profile="low",narration="voice/narration.wav",resume=True)
    assert v["frames"]==144 and v["audio"]
    # Model/voice files are not included in evidence artifacts.
    (out/"voice-evidence.json").write_bytes(canonical({"narration":result,"film_frames":v["frames"],
          "speech_seconds":n/24000,"wav_sha256":file_sha(wav),"film_sha256":v["files"]["film.mp4"],
          "acquisition":"explicit official release files, local SHA-256 recorded; publisher release API did not supply digests",
          "runtime":"CPU, Python DNS/connect audit guard; English only"}))
    print((out/"voice-evidence.json").read_text(encoding="utf-8"))
if __name__=="__main__":main()
