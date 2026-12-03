"""Real Chromium cinematic authoring, frame seeking and export proof."""
from pathlib import Path
import json,os,socket,subprocess,sys,time
from playwright.sync_api import sync_playwright
from PIL import Image
from aetheratlas.cinema_demo import create_demo
from aetheratlas.project import file_sha

def wait(predicate,timeout=45):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if predicate():return
        time.sleep(.1)
    raise AssertionError("cinema browser condition not reached")

def run():
    out=Path("verification-j").resolve();out.mkdir(exist_ok=True)
    root=out/"browser-cinema";create_demo(root,seconds=1)
    before=file_sha(root/"project.json")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    with (out/"cinema-browser.log").open("wb") as log:
        proc=subprocess.Popen([sys.executable,"-m","aetheratlas.cli","preview",str(root),"--port",str(port)],stdout=log,stderr=subprocess.STDOUT)
        try:
            from urllib.request import urlopen
            for _ in range(150):
                try:
                    with urlopen(base,timeout=.5) as res:
                        if res.status==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("local cinema studio did not start")
            with sync_playwright() as pw:
                args={"headless":True}
                if os.environ.get("ATLAS_CHROMIUM"):args["executable_path"]=os.environ["ATLAS_CHROMIUM"]
                browser=pw.chromium.launch(**args)
                page=browser.new_page(viewport={"width":1440,"height":1080},device_scale_factor=1,accept_downloads=True)
                errors=[];requests=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("request",lambda req:requests.append(req.url))
                page.goto(base);page.get_by_role("link",name="Cinema",exact=True).click()
                wait(lambda:"Rendered frame 0 " in page.locator("#j-status").inner_text())
                assert page.locator("#j-shots .shot").count()==4
                page.locator("#j-frame-number").fill("23");page.locator("#j-seek").click()
                wait(lambda:"Rendered frame 23 " in page.locator("#j-status").inner_text())
                page.locator("#j-next").click();wait(lambda:"Rendered frame 24 " in page.locator("#j-status").inner_text())
                meta=json.loads(page.locator("#j-metadata").inner_text())
                assert meta["kind"]=="relief" and meta["visible_pixels"]>100
                page.locator("#j-shots .shot").nth(2).click()
                wait(lambda:"Rendered frame 48 " in page.locator("#j-status").inner_text())
                page.locator("#j-alpha").check()
                page.locator("#j-frame-number").fill("56");page.locator("#j-seek").click()
                wait(lambda:"Rendered frame 56 " in page.locator("#j-status").inner_text())
                with page.expect_download() as downloaded:page.locator("#j-png").click()
                downloaded.value.save_as(str(out/"browser-alpha.png"))
                with Image.open(out/"browser-alpha.png") as im:
                    assert im.mode=="RGBA" and im.getpixel((0,0))[3]==0
                page.locator("#j-alpha").uncheck();page.locator("#j-seek").click()
                wait(lambda:"Rendered frame 56 " in page.locator("#j-status").inner_text())
                page.locator("#j-image").screenshot(path=str(out/"cinema-browser-frame.png"))
                doc=json.loads(page.locator("#j-document").input_value());doc["title"]="Verified local cinema"
                page.locator("#j-document").fill(json.dumps(doc));page.locator("#j-save").click()
                wait(lambda:page.locator("#j-title").inner_text()=="Verified local cinema" and page.locator("#j-status").inner_text().startswith("Rendered frame"))
                page.locator("#j-reload").click()
                wait(lambda:page.locator("#j-title").inner_text()=="Verified local cinema" and page.locator("#j-status").inner_text().startswith("Rendered frame"))
                assert file_sha(root/"project.json")==before
                assert not errors,errors
                assert all(u.startswith(base+"/") or u.startswith("blob:") for u in requests),requests
                browser.close()
            (out/"cinema-browser.txt").write_text("Actual Chromium: chapter/shot selection, exact frame seek, globe/relief transition, transparent PNG download, editable revision save/reload; original map unchanged, loopback only.\n",encoding="utf-8")
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=="__main__":run()
