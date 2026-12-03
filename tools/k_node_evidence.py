"""Execute native pinned MotionStudio importer and standalone HyperFrames."""
from pathlib import Path
import json,subprocess,sys,shutil,os
from aetheratlas.demo import create_example
from aetheratlas.exchange import plate
from aetheratlas.project import canonical,file_sha
from atlas_exchange.adapt import adapt,PINS

def run(args,cwd=None):
    try:return subprocess.run(list(map(str,args)),cwd=cwd,check=True,timeout=600,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        print(e.stdout.decode(errors="replace"),flush=True);print(e.stderr.decode(errors="replace"),file=sys.stderr,flush=True);raise

def main():
    c=Path(sys.argv[1]).resolve();out=Path("verification-k").resolve();out.mkdir(exist_ok=True)
    root=create_example(out/"node-workspace",seconds=1)
    bundle=out/"node-plate";m=plate(root,bundle,profile="low",transparent=True,hold_frames=72)
    motion=out/"motion";adapt(bundle,"aethermotion",motion)
    desc=json.loads((motion/"media-import.json").read_text(encoding="utf-8"))
    mr=c/"aethermotion"
    assert run(["git","-C",mr,"rev-parse","HEAD"]).stdout.decode().strip()==PINS["aethermotion"]["sha"]
    # Actual native importer against a disposable checkout, not a remote write.
    args=["node","scripts/media-import.mjs","add",motion/"figure.png","--id",desc["id"],"--licence",desc["licence"],"--source",desc["source"],"--attribution",desc["attribution"]]
    run(args,cwd=mr)
    run(["node","scripts/media-import.mjs","verify"],cwd=mr)
    lock=json.loads((mr/"public/media/media.lock.json").read_text(encoding="utf-8"))
    entry=lock["media"][desc["id"]]
    assert entry["sha256"]==file_sha(motion/"figure.png") and entry["width"]==640 and entry["height"]==360 and entry["alpha"]
    hr=c/"hyperframes";assert run(["git","-C",hr,"rev-parse","HEAD"]).stdout.decode().strip()==PINS["hyperframes"]["sha"]
    h=out/"hyperframes";adapt(bundle,"hyperframes",h)
    vendor=h/"assets/vendor";vendor.mkdir(parents=True)
    shutil.copyfile(hr/"node_modules/gsap/dist/gsap.min.js",vendor/"gsap.min.js")
    cli=hr/"node_modules/.bin/hyperframes"
    lint=run([cli,"lint"],cwd=h)
    (out/"hyperframes-lint.txt").write_bytes(lint.stdout+lint.stderr)
    run([cli,"render","--output",h/"consumer.mp4","--fps","24"],cwd=h)
    data=json.loads(run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_streams","-of","json",h/"consumer.mp4"]).stdout)
    v=data["streams"][0];assert (v["width"],v["height"],v["r_frame_rate"],int(v["nb_read_frames"]))==(640,360,"24/1",72)
    report={"aethermotion":{"consumer_sha":PINS["aethermotion"]["sha"],"entry":entry,"qualification":"Actual native image importer and verify; no timeline render or MP4 ingress claim"},
            "hyperframes":{"consumer_sha":PINS["hyperframes"]["sha"],"version":"0.9.37","frames":72,"fps":24,"sha256":file_sha(h/"consumer.mp4"),"qualification":"Standalone local composition, not native AetherRendering scene import"}}
    (out/"node-consumer-evidence.json").write_bytes(canonical(report));print(json.dumps(report,ensure_ascii=True))
if __name__=="__main__":main()
