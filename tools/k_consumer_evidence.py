"""Real pinned Python consumer executions. No consumer source copied to Atlas."""
from pathlib import Path
import json,sys,shutil,subprocess
import numpy as np
from PIL import Image
from aetheratlas.demo import create_example
from aetheratlas.exchange import plate
from aetheratlas.project import canonical,file_sha,ASSETS
from atlas_exchange.adapt import adapt,PINS

def run(args,cwd=None):
    return subprocess.run(list(map(str,args)),cwd=cwd,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240)

def main():
    consumers=Path(sys.argv[1]).resolve();out=Path("verification-k").resolve();out.mkdir(exist_ok=True)
    root=create_example(out/"consumer-workspace",seconds=1)
    original=file_sha(root/"project.json")
    bundle=out/"consumer-plate";m=plate(root,bundle,profile="low",hold_frames=72)
    alpha=out/"alpha-plate";plate(root,alpha,profile="low",transparent=True,hold_frames=72)
    report={}
    for name in ("aetherpaper","aetherscholar","docuframe"):
        head=run(["git","-C",consumers/name,"rev-parse","HEAD"]).stdout.decode().strip()
        assert head==PINS[name]["sha"],(name,head)
    # Verify the public upstream tree exactly matches the privately archived
    # source tree; no dependence on credentials for the private archive.
    tree=run(["git","-C",consumers/"docuframe","rev-parse","HEAD^{tree}"]).stdout.decode().strip()
    assert tree=="0203b82932e048f30dcf973a91841c0bd21bc363",tree
    # Block Python networking during actual imports/rendering; no external
    # subprocesses other than local FFmpeg/ffprobe/Git are required.
    def deny(event,args):
        if event in ("socket.connect","socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr"):
            raise RuntimeError("network forbidden during consumer proof")
    sys.addaudithook(deny)
    sys.path.insert(0,str(consumers/"aetherpaper"/"src"))
    from aetherpaper.model import load_project
    from aetherpaper.renderer import snapshot,render
    for name,src in (("paper-opaque",bundle),("paper-alpha",alpha)):
        dst=out/name;adapt(src,"aetherpaper",dst)
        p=load_project(dst/"project.json")
        assert p.duration==3 and p.canvas["fps"]==24
        shot=snapshot(p,1.,dst/"consumer-preview.png")
        rendered=np.asarray(Image.open(shot).convert("RGB"),dtype=np.int16)
        source=np.asarray(Image.open(dst/"figure.png").convert("RGBA"),dtype=np.int16)
        opaque=source[:,:,3]==255
        assert np.any(opaque)
        diff=np.abs(rendered[opaque]-source[:,:,:3][opaque])
        assert diff.max()==0,(name,int(diff.max()))
        if name=="paper-alpha":
            assert np.any(source[:,:,3]==0)
            assert np.any(rendered[source[:,:,3]==0]!=source[:,:,:3][source[:,:,3]==0])
        else:
            video=render(p,dst/"consumer.mp4")
            assert video["frames"]==72 and video["fps"]==24
            meta=json.loads(run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_streams","-of","json",dst/"consumer.mp4"]).stdout)
            assert int(meta["streams"][0]["nb_read_frames"])==72
        report[name]={"consumer_sha":PINS["aetherpaper"]["sha"],"opaque_pixel_max_error":int(diff.max()),"duration":p.duration,"fps":24,"frames":72,"snapshot_sha256":file_sha(shot),"actual_movie":name=="paper-opaque"}
    sys.path.insert(0,str(consumers/"aetherscholar"))
    from aetherscholar.store import Store
    from aetherscholar.exports import import_works,read_document
    dst=out/"scholar";adapt(bundle,"aetherscholar",dst)
    store=Store(dst/"consumer.sqlite")
    try:
        ids=import_works(store,dst/"works.json");assert len(ids)==1
        doc_ids=store.add_documents(ids[0],read_document(dst/"figure.md"))
        assert len(doc_ids)==1
        row=store.one("SELECT content FROM documents WHERE id=?",(doc_ids[0],))
        assert row["content"]==(dst/"figure.md").read_text(encoding="utf-8")
        assert "Source bibliography" in row["content"] and m["producer_sha256"] in row["content"]
        report["aetherscholar"]={"consumer_sha":PINS["aetherscholar"]["sha"],"work_ids":ids,"document_ids":doc_ids,"exact_text_sha256":file_sha(dst/"figure.md"),"qualification":"Actual Markdown text import; figure remains a linked external asset"}
    finally:store.db.close()
    # Actual DocuFrame photo preparation and frame renderer, with local
    # pinned Atlas fonts supplied through the consumer's project font API.
    sys.path.insert(0,str(consumers/"docuframe"/"core"))
    from docuframe.assets import prep_photos,textures
    from docuframe.render import make
    dst=out/"docuframe";adapt(bundle,"docuframe",dst,caption="Atlas map plate")
    fonts=dst/"fonts";fonts.mkdir()
    for role in ("cond","label","labelm","serif","mono","hand","display","body","number","text","caption"):
        shutil.copyfile(ASSETS/("NotoSerif-Regular.ttf" if role=="serif" else "NotoSans-Regular.ttf"),fonts/(role+".ttf"))
    assert prep_photos(dst,"natural")
    textures(dst/"assets"/"prep")
    film,renderer,builder,style=make(dst,"16:9","640x360")
    assert film.fps==24 and film.duration==3
    assert builder.sources==[json.loads((dst/"film.json").read_text(encoding="utf-8"))["beats"][0]["source"]]
    assert builder.photos_used==["P01"]
    frames=[]
    for i in [0,24,48,71]:
        im=Image.fromarray(renderer.frame_rgb(i))
        assert im.size==(640,360)
        p=dst/f"consumer-{i:03d}.png";im.save(p);frames.append(file_sha(p))
    assert len(set(frames))>1
    # Native frame loop, exact FPS and length; no automatic voice/asset fetch.
    import io
    from aetheratlas.video import executable
    proc=subprocess.Popen([executable("ffmpeg"),"-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","640x360","-r","24","-i","pipe:0","-c:v","libx264","-pix_fmt","yuv420p","-an",str(dst/"consumer.mp4")],stdin=subprocess.PIPE)
    try:
        for i in range(72):proc.stdin.write(renderer.frame_rgb(i).tobytes())
        proc.stdin.close();assert proc.wait(timeout=120)==0
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    meta=json.loads(run(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_streams","-of","json",dst/"consumer.mp4"]).stdout)
    assert int(meta["streams"][0]["nb_read_frames"])==72
    report["docuframe"]={"consumer_sha":PINS["docuframe"]["sha"],"tree_sha":tree,"frames":72,"fps":24,"source_line":builder.sources[0],"photos_used":builder.photos_used,"sample_frames_sha256":frames,"movie_sha256":file_sha(dst/"consumer.mp4"),"qualification":"Silent photo beat, actual pinned engine; natural JPEG prep; no archive fetching"}
    assert file_sha(root/"project.json")==original
    (out/"python-consumer-evidence.json").write_bytes(canonical(report))
    print(json.dumps(report,ensure_ascii=True))
if __name__=="__main__":main()
