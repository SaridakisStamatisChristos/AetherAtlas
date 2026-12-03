"""Actual local Chromium authoring and rendered historical comparison proof."""
from pathlib import Path
import json
import os
import socket
import subprocess
import sys
import time
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright
from aetheratlas.history_demo import create_history_demo
from aetheratlas.history_store import LabStore
from aetheratlas.project import file_sha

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
    raise AssertionError("history browser condition not reached: "+str(last))

def run():
    output=Path("verification-h").resolve()
    output.mkdir(exist_ok=True)
    root=output/"browser-history-workspace"
    create_history_demo(root)
    original=file_sha(root/"project.json")
    scan=output/"synthetic-reference.png"
    im=Image.new("RGB",(100,80),"#e9dfc5");d=ImageDraw.Draw(im)
    for x in range(10,100,10):
        d.line((x,0,x,80),fill="#a9a28d")
    for y in range(10,80,10):
        d.line((0,y,100,y),fill="#a9a28d")
    d.polygon([(15,15),(85,15),(85,65),(15,65)],outline="#374b5c",width=2)
    d.rectangle((30,30,45,45),outline="#865139",width=1)
    im.save(scan)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    with (output/"history-browser-server.log").open("wb") as log:
        proc=subprocess.Popen([sys.executable,"-m","aetheratlas.cli","preview",str(root),"--port",str(port)],stdout=log,stderr=subprocess.STDOUT)
        try:
            from urllib.request import urlopen
            for _ in range(150):
                try:
                    with urlopen(base,timeout=.5) as res:
                        if res.status==200:
                            break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("local history studio did not start")
            with sync_playwright() as pw:
                args={"headless":True}
                if os.environ.get("ATLAS_CHROMIUM"):
                    args["executable_path"]=os.environ["ATLAS_CHROMIUM"]
                browser=pw.chromium.launch(**args)
                page=browser.new_page(viewport={"width":1440,"height":1080},device_scale_factor=1)
                errors=[];requests=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("request",lambda req:requests.append(req.url))
                page.goto(base)
                page.get_by_role("link",name="History lab").click()
                wait(lambda:page.locator("#h-main").is_visible())
                def lab():
                    return json.loads(page.locator("#h-json").input_value())
                page.locator("#h-query-run").click()
                wait(lambda:page.locator("#h-results .account").count()==2)
                result=page.locator("#h-results").inner_text()
                assert "241 entrants / 14 nations" in result and "176 participants / 13 countries" in result
                assert "25 March 1896 (Julian)" in result
                page.locator("#h-render").click()
                wait(lambda:page.locator("#h-comparison").is_visible() and page.locator("#h-comparison").evaluate("(e)=>e.naturalWidth===1600"))
                page.locator("#h-comparison").screenshot(path=str(output/"history-browser-comparison.png"))
                page.locator("#h-search-name").fill("ΑΘΗΝΑ")
                page.locator("#h-search-language").fill("el")
                page.locator("#h-search").click()
                wait(lambda:page.locator("#h-candidates .candidate").count()==1)
                page.locator("#h-candidate").select_option("0")
                page.locator("#h-resolution-id").fill("browser-confirm")
                page.locator("#h-rationale").fill("Explicit source and city anchor review")
                page.locator("#h-confirm").click()
                wait(lambda:len(lab()["resolutions"])==1)
                assert lab()["resolutions"][0]["place_id"]=="athens"
                doc=lab();doc["sources"].append({"id":"qa-scan","title":"Synthetic control grid — NOT historical evidence",
                    "rights":"Original synthetic fixture","locator":"tools/browser_history_smoke.py"})
                page.locator("#h-json").fill(json.dumps(doc,ensure_ascii=False))
                page.locator("#h-save").click()
                wait(lambda:any(s["id"]=="qa-scan" for s in lab()["sources"]))
                page.locator("#h-scan-file").set_input_files(str(scan))
                page.locator("#h-scan-id").fill("grid")
                page.locator("#h-scan-title").fill("Synthetic control grid")
                page.locator("#h-scan-source").select_option("qa-scan")
                page.locator("#h-rights").fill("Original generated test image")
                page.locator("#h-rights-confirm").check()
                page.locator("#h-upload").click()
                wait(lambda:len(lab()["scans"])==1 and page.locator("#h-scan").input_value()=="grid")
                stage=page.locator("#h-scan-stage")
                def click_raw(x,y):
                    stage.scroll_into_view_if_needed()
                    coords=stage.evaluate("(e,p)=>{const a=e.createSVGPoint();a.x=p[0];a.y=p[1];const b=a.matrixTransform(e.getScreenCTM());return [b.x,b.y]}",[x,y])
                    page.mouse.click(*coords)
                for i,(x,y) in enumerate([(10,10),(90,10),(90,70),(10,70),(50,40)]):
                    page.locator("#h-control-mode").click()
                    click_raw(x,y)
                    px,py=map(float,page.locator("#h-pixel").input_value().split(","))
                    page.locator("#h-control-id").fill(f"p{i}")
                    page.locator("#h-lon").fill(str(22+.01*px+.002*py))
                    page.locator("#h-lat").fill(str(39-.001*px-.01*py))
                    page.locator("#h-control-source").select_option("qa-scan")
                    page.locator("#h-holdout").set_checked(i==4)
                    page.locator("#h-control-save").click()
                    wait(lambda:len(lab()["scans"][0]["controls"])==i+1)
                page.locator("#h-fit").click()
                wait(lambda:"holdout" in page.locator("#h-fit-output").inner_text())
                fit=json.loads(page.locator("#h-fit-output").inner_text())
                assert fit["fit"]["count"]==4 and fit["holdout"]["count"]==1 and fit["holdout"]["max_metres"]<1e-4
                page.locator("#h-region-id").fill("digitized-grid")
                page.locator("#h-region-title").fill("Synthetic digitization — not historical")
                page.locator("#h-outer").click()
                for x,y in [(15,15),(85,15),(85,65),(15,65)]:
                    click_raw(x,y)
                page.locator("#h-close-ring").click()
                page.locator("#h-hole").click()
                for x,y in [(30,30),(45,30),(45,45),(30,45)]:
                    click_raw(x,y)
                page.locator("#h-close-ring").click()
                page.locator("#h-region-save").click()
                wait(lambda:len(lab()["regions"])==1 and len(lab()["regions"][0]["rings"])==2)
                old=lab()["regions"][0]["rings"][0][1]
                page.locator("#h-ring-index").fill("0")
                page.locator("#h-vertex-index").fill("1")
                page.locator("#h-move-vertex").click()
                click_raw(82,16)
                page.locator("#h-region-save").click()
                wait(lambda:lab()["regions"][0]["rings"][0][1]!=old)
                page.locator("#h-ring-index").fill("1")
                page.locator("#h-remove-hole").click()
                page.locator("#h-region-save").click()
                wait(lambda:len(lab()["regions"][0]["rings"])==1)
                page.locator("#h-undo").click()
                wait(lambda:len(lab()["regions"][0]["rings"])==2)
                page.locator("#h-redo").click()
                wait(lambda:len(lab()["regions"][0]["rings"])==1)
                page.locator("#h-undo").click()
                wait(lambda:len(lab()["regions"][0]["rings"])==2)
                page.locator("#h-region").select_option("digitized-grid")
                stage.screenshot(path=str(output/"history-browser-digitization.png"))
                page.locator("#h-link-region").click()
                wait(lambda:any(n.get("digitized_id")=="digitized-grid" for n in lab()["nodes"]))
                page.locator("#h-save").click()
                wait(lambda:any(n.digitized_id=="digitized-grid" for n in LabStore(root).snapshot()[0].nodes))
                page.locator("#h-audit").click()
                wait(lambda:"region_overlap_warnings" in page.locator("#h-audit-output").inner_text())
                page.locator("#h-reload").click()
                wait(lambda:len(lab()["scans"])==1 and len(lab()["regions"][0]["rings"])==2)
                assert file_sha(root/"project.json")==original
                assert not errors,errors
                assert all(u.startswith(base+"/") or u.startswith("blob:") for u in requests),requests
                browser.close()
            (output/"history-browser.txt").write_text("Actual Chromium: source comparison and PNG, Greek search and confirmation, rights-gated original upload, four affine control points plus one holdout, polygon/hole authoring, vertex move, remove hole, undo/redo, qualified node link, reload, audit; film unchanged; only loopback requests.\n",encoding="utf-8")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait()

if __name__=="__main__":
    run()
