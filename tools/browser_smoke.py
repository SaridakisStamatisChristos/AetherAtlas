"""Actual browser edit/save/pick/export and independent Chromium SVG parity."""
from pathlib import Path
import os
import json
import socket
import subprocess
import sys
import time
from io import BytesIO

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
from aetheratlas.demo import create_example
from aetheratlas.project import read_json
from aetheratlas.render import DisplayList,rect,path,render_frame
from aetheratlas.segment import read_segment
from aetheratlas.workspace import Workspace

def wait(predicate,timeout=30):
    end=time.monotonic()+timeout
    last=None
    while time.monotonic()<end:
        try:
            last=predicate()
            if last:
                return
        except Exception as exc:
            last=str(exc)
        time.sleep(.1)
    raise AssertionError("browser condition did not become true: "+str(last))


def run():
    output=Path("verification-output").resolve()
    output.mkdir(exist_ok=True)
    root=create_example(output/"browser-workspace",seconds=2)
    w=Workspace(root)
    a,rev=w.snapshot()
    doc=a.project.model_dump(mode="json")
    doc["settings"]["frames"]=48
    doc["settings"]["width"]=640
    doc["settings"]["height"]=360
    scene=doc["scenes"][0]
    scene["end_frame"]=48
    for t in scene["tracks"]:
        t["keys"][-1]["frame"]=47
    for o in scene["overlays"]:
        o["end_frame"]=48
    w.save(doc,rev)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    with (output/"browser-server.log").open("wb") as log:
        proc=subprocess.Popen([sys.executable,"-m","aetheratlas.cli","preview",str(root),"--port",str(port)],
                              stdout=log,stderr=subprocess.STDOUT)
        try:
            from urllib.request import urlopen
            for _ in range(100):
                try:
                    with urlopen(base,timeout=.5) as response:
                        if response.status==200:
                            break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("local studio did not start")
            with sync_playwright() as pw:
                args={"headless":True}
                if os.environ.get("ATLAS_CHROMIUM"):
                    args["executable_path"]=os.environ["ATLAS_CHROMIUM"]
                browser=pw.chromium.launch(**args)
                page=browser.new_page(viewport={"width":1440,"height":920},device_scale_factor=1)
                requests=[]
                page.on("request",lambda req: requests.append(req.url))
                page.goto(base)
                wait(lambda:(page.locator("#preview").get_attribute("src") or "").startswith("blob:"))
                page.locator("#title").fill("Browser proof / Αθήνα")
                page.locator("#title").press("Tab")
                wait(lambda:page.locator("#project-name").inner_text()=="Browser proof / Αθήνα")
                assert read_json(root/"project.json")["title"]=="Browser proof / Αθήνα"
                page.locator("#theme").select_option("cinematic-dark")
                wait(lambda:json.loads(page.locator("#project-json").input_value())["settings"]["theme"]=="cinematic-dark")
                page.locator("#undo").click()
                wait(lambda:json.loads(page.locator("#project-json").input_value())["settings"]["theme"]=="vintage-atlas")
                page.locator("#redo").click()
                wait(lambda:json.loads(page.locator("#project-json").input_value())["settings"]["theme"]=="cinematic-dark")
                page.locator("#next").click()
                wait(lambda:page.locator("#clock").inner_text().startswith("2 /"))
                page.locator("#preview").click()
                wait(lambda:"," in page.locator("#pick").inner_text())
                page.locator("#track-target").select_option("camera.rotation")
                page.locator("#track-value").fill("8")
                page.locator("#key").click()
                wait(lambda:any(t["target"]=="camera.rotation" for t in json.loads(page.locator("#project-json").input_value())["scenes"][0]["tracks"]))
                def project():
                    return json.loads(page.locator("#project-json").input_value())
                def tracks():
                    return {t["target"]:t["keys"] for t in project()["scenes"][0]["tracks"]}
                page.locator("#track-target").select_option("camera.center_lon")
                page.locator("#track-value").fill("20")
                page.locator("#key").click()
                wait(lambda:"camera.center_lat" in tracks())
                page.locator("#next").click()
                page.locator("#track-target").select_option("camera.center_lat")
                page.locator("#track-value").fill("40")
                page.locator("#key").click()
                wait(lambda:len(tracks()["camera.center_lon"])==2)
                page.locator("#keys button").filter(has_text="2:").click()
                page.locator("#next").click()
                page.locator("#move-key").click()
                wait(lambda:[k["frame"] for k in tracks()["camera.center_lon"]]==[1,3])
                page.locator("#delete-key").click()
                wait(lambda:[k["frame"] for k in tracks()["camera.center_lat"]]==[1])
                page.get_by_role("button",name="Lock cities",exact=True).click()
                wait(lambda:project()["scenes"][0]["layers"][1]["locked"])
                page.get_by_text("cities · points",exact=True).click()
                assert page.locator("#layer-label").is_disabled()
                page.get_by_role("button",name="Unlock cities",exact=True).click()
                wait(lambda:not project()["scenes"][0]["layers"][1]["locked"])
                page.locator("#source-select").select_option("illustration")
                source=json.loads(page.locator("#source-json").input_value())
                source["title"]="Original illustration / browser test"
                page.locator("#source-json").fill(json.dumps(source))
                page.locator("#apply-source").click()
                wait(lambda:any(s["title"]==source["title"] for s in project()["sources"]))
                fixture={"type":"FeatureCollection","features":[{"type":"Feature","id":"browser-point","geometry":{"type":"Point","coordinates":[20,39]}}]}
                page.locator("#import-file").set_input_files({"name":"browser.geojson","mimeType":"application/geo+json","buffer":json.dumps(fixture).encode()})
                page.locator("#import-source").select_option("illustration")
                page.locator("#import-id").fill("browser-data")
                page.locator("#import").click()
                wait(lambda:any(d["id"]=="browser-data" for d in project()["datasets"]))
                page.locator("#dataset-select").select_option("browser-data")
                page.once("dialog",lambda d:d.accept("browser-layer"))
                page.locator("#add-dataset").click()
                wait(lambda:any(l["id"]=="browser-layer" for l in project()["scenes"][0]["layers"]))
                page.locator("#scrub").fill("24")
                wait(lambda:page.locator("#clock").inner_text().startswith("25 /"))
                page.once("dialog",lambda d:d.accept("second"))
                page.locator("#split-scene").click()
                wait(lambda:len(project()["scenes"])==2)
                page.locator("#srt-file").set_input_files({"name":"browser.srt","mimeType":"text/plain","buffer":b"1\n00:00:00,000 --> 00:00:02,000\nActual imported caption\n"})
                page.once("dialog",lambda d:d.accept())
                page.locator("#import-srt").click()
                wait(lambda:all(any(o["text"]=="Actual imported caption" for o in s["overlays"]) for s in project()["scenes"]))
                page.reload()
                wait(lambda:page.locator("#project-name").inner_text()=="Browser proof / Αθήνα")
                assert page.locator("#theme").input_value()=="cinematic-dark"
                wait(lambda:(page.locator("#preview").get_attribute("src") or "").startswith("blob:"))
                # Rapid manual scrubbing must converge to the last requested frame.
                page.evaluate("""() => {const e=document.getElementById('scrub');
                  for(const value of [3,20,5,39,12,47]){e.value=String(value);
                    e.dispatchEvent(new Event('input',{bubbles:true}));}}""")
                wait(lambda:page.locator("#status").inner_text().startswith("Frame 47 ·"))
                assert page.locator("#clock").inner_text().startswith("48 /")
                # Compare actual displayed pixels to an independent final API render.
                # CSP permits blob images (img-src) but not fetch(blob:) (connect-src).
                # Decode the already displayed image, not its URL via fetch.
                proof=page.evaluate("""async () => {
                  const image=document.getElementById('preview');
                  const src=image.src;
                  await image.decode();
                  const project=await (await fetch('/api/project')).json();
                  const response=await fetch('/api/preview?'+new URLSearchParams({frame:'47',revision:project.revision}));
                  if(!response.ok)throw Error('reference preview HTTP '+response.status);
                  const reference=await createImageBitmap(await response.blob());
                  try {
                    const w=image.naturalWidth,h=image.naturalHeight;
                    if(!w||!h||w!==reference.width||h!==reference.height||image.src!==src)
                      throw Error('display image changed or dimensions mismatch');
                    const canvas=document.createElement('canvas');
                    canvas.width=w;canvas.height=h;
                    const ctx=canvas.getContext('2d',{willReadFrequently:true});
                    ctx.drawImage(image,0,0);
                    const a=ctx.getImageData(0,0,w,h).data;
                    ctx.clearRect(0,0,w,h);
                    ctx.drawImage(reference,0,0);
                    const b=ctx.getImageData(0,0,w,h).data;
                    let differences=0;
                    for(let i=0;i<a.length;i++)if(a[i]!==b[i])differences++;
                    return {width:w,height:h,differences,frame:47};
                  } finally {reference.close();}
                }""")
                assert proof["differences"]==0,proof
                (output/"browser-latest-preview.json").write_text(json.dumps(proof,indent=2),encoding="utf-8")
                page.screenshot(path=str(output/"studio-browser.png"))
                page.on("dialog",lambda dialog:dialog.dismiss())
                assert len(project()["scenes"])==2
                assert any(d["id"]=="browser-data" for d in project()["datasets"])
                page.locator("#export").click()
                wait(lambda:page.locator("#job").inner_text().startswith(("running","queued")))
                page.locator("#cancel").click()
                wait(lambda:page.locator("#job").inner_text().startswith(("cancelled","failed","completed")),timeout=180)
                assert page.locator("#job").inner_text().startswith("cancelled"),page.locator("#job").inner_text()
                page.locator("#resume").click()
                wait(lambda:page.locator("#job").inner_text().startswith(("completed","failed")),timeout=180)
                assert page.locator("#job").inner_text().startswith("completed"),page.locator("#job").inner_text()
                segment=read_segment(next((root/"exports").glob("*.segment.json")))
                assert segment.frames==48
                assert not [u for u in requests if u.startswith(("http:","https:")) and not u.startswith(base+"/")]
                # Chromium parses and paints the SVG independently of Skia.
                display=DisplayList(100,100,"parity",(),(rect(0,0,100,100,"#ffffff"),path("M10 10L90 10L90 90L10 90ZM30 30L70 30L70 70L30 70Z",fill="#ff0000")))
                other=browser.new_page(viewport={"width":100,"height":100},device_scale_factor=1)
                other.set_content('<style>html,body{margin:0;width:100px;height:100px;overflow:hidden}svg{display:block}</style>'+display.svg().decode())
                browser_pixels=np.asarray(Image.open(BytesIO(other.screenshot())).convert("RGB"),dtype=np.int16)
                skia_pixels=np.asarray(Image.open(BytesIO(render_frame(display))).convert("RGB"),dtype=np.int16)
                fraction=float(np.mean(np.max(np.abs(browser_pixels-skia_pixels),axis=2)<=8))
                assert fraction>=.99,fraction
                assert tuple(browser_pixels[50,50])==(255,255,255)
                (output/"browser-parity.txt").write_text(f"Independent Chromium/Skia simple geometry parity: {fraction:.8f}\nActual UI edits, atomic paired keys, layer locks, source and GeoJSON import, animated scene split, SRT import, undo/redo, map pick, reload, cancellation/resume and verified MP4 export passed.\n",encoding="utf-8")
                # Independently rasterize all ten actual theme/ratio SVG plates.
                parity=[]
                for filename in sorted(output.glob("theme-*.svg")):
                    png=filename.with_suffix(".png")
                    expected=np.asarray(Image.open(png).convert("RGB"),dtype=np.int16)
                    h,w=expected.shape[:2]
                    other.set_viewport_size({"width":w,"height":h})
                    other.set_content('<style>html,body{margin:0;overflow:hidden}svg{display:block}</style>'+filename.read_text(encoding="utf-8"))
                    actual=np.asarray(Image.open(BytesIO(other.screenshot())).convert("RGB"),dtype=np.int16)
                    delta=np.abs(expected-actual)
                    within=float(np.mean(np.max(delta,axis=2)<=20))
                    mae=float(delta.mean())
                    parity.append({"file":filename.name,"fraction_within_20":within,"mean_absolute_error":mae})
                    assert within>=.90 and mae<=5,(filename.name,within,mae)
                assert len(parity)==10
                (output/"theme-browser-parity.json").write_text(json.dumps(parity,indent=2),encoding="utf-8")
                browser.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

if __name__=="__main__":
    run()
