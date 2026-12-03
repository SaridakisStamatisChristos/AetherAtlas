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
    root=create_example(output/"browser-workspace",seconds=1)
    w=Workspace(root)
    a,rev=w.snapshot()
    doc=a.project.model_dump(mode="json")
    doc["settings"]["frames"]=8
    doc["settings"]["width"]=640
    doc["settings"]["height"]=360
    scene=doc["scenes"][0]
    scene["end_frame"]=8
    for t in scene["tracks"]:
        t["keys"][-1]["frame"]=7
    for o in scene["overlays"]:
        o["end_frame"]=8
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
                page.reload()
                wait(lambda:page.locator("#project-name").inner_text()=="Browser proof / Αθήνα")
                assert page.locator("#theme").input_value()=="cinematic-dark"
                wait(lambda:(page.locator("#preview").get_attribute("src") or "").startswith("blob:"))
                page.screenshot(path=str(output/"studio-browser.png"))
                page.on("dialog",lambda dialog:dialog.dismiss())
                page.locator("#export").click()
                wait(lambda:page.locator("#job").inner_text().startswith(("completed","failed")),timeout=180)
                assert page.locator("#job").inner_text().startswith("completed"),page.locator("#job").inner_text()
                segment=read_segment(next((root/"exports").glob("*.segment.json")))
                assert segment.frames==8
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
                (output/"browser-parity.txt").write_text(f"Independent Chromium/Skia simple geometry parity: {fraction:.8f}\nActual UI edits, undo/redo, map pick, reload and verified MP4 export passed.\n",encoding="utf-8")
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
