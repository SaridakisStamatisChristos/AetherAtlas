"""Real Chromium linked-query and export acceptance; no mocked API."""
from pathlib import Path
import csv
import json
import os
import socket
import subprocess
import sys
import time
from playwright.sync_api import sync_playwright
from aetheratlas.analysis_demo import create_analysis_demo
from aetheratlas.project import file_sha

def wait(predicate,timeout=30):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if predicate(): return
        time.sleep(.1)
    raise AssertionError("analysis browser condition not reached")

def run():
    out=Path("verification-i").resolve();out.mkdir(exist_ok=True)
    root=out/"browser-workspace";create_analysis_demo(root)
    original=file_sha(root/"project.json")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    with (out/"analysis-browser.log").open("wb") as log:
        proc=subprocess.Popen([sys.executable,"-m","aetheratlas.cli","preview",str(root),"--port",str(port)],stdout=log,stderr=subprocess.STDOUT)
        try:
            from urllib.request import urlopen
            for _ in range(150):
                try:
                    with urlopen(base,timeout=.5) as res:
                        if res.status==200:break
                except OSError:time.sleep(.1)
            else:raise RuntimeError("local analysis studio did not start")
            with sync_playwright() as pw:
                args={"headless":True}
                if os.environ.get("ATLAS_CHROMIUM"):args["executable_path"]=os.environ["ATLAS_CHROMIUM"]
                browser=pw.chromium.launch(**args)
                page=browser.new_page(viewport={"width":1440,"height":1080},device_scale_factor=1,accept_downloads=True)
                errors=[];requests=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("request",lambda req:requests.append(req.url))
                page.goto(base)
                page.get_by_role("link",name="Analysis lab").click()
                wait(lambda:page.locator("#i-status").inner_text().startswith("Linked query:"))
                assert page.locator("#i-table tr").count()==3
                scale=page.locator("#i-scale").inner_text()
                page.locator("#i-time").select_option("2005")
                page.locator("#i-compare").select_option("2010")
                page.locator("#i-refresh").click()
                wait(lambda:"2005" in page.locator("#i-status").inner_text())
                assert page.locator("#i-scale").inner_text()==scale
                assert "missing numerator" in page.locator("#i-table").inner_text()
                page.locator("#i-table").get_by_role("button",name="west",exact=True).click()
                wait(lambda:"selected west" in page.locator("#i-status").inner_text())
                assert "16" in page.locator("#i-series").inner_text()
                page.locator("#i-filter").select_option("west")
                page.locator("#i-refresh").click()
                wait(lambda:"1 regions" in page.locator("#i-status").inner_text())
                assert page.locator("#i-table tr").count()==1
                assert page.locator("#i-scale").inner_text()==scale
                wait(lambda:page.locator("#i-figure").evaluate("(e)=>e.complete&&e.naturalWidth===1600"))
                page.locator("#i-figure").screenshot(path=str(out/"analysis-browser-figure.png"))
                with page.expect_download() as downloaded:page.locator("#i-csv").click()
                downloaded.value.save_as(str(out/"browser-current.csv"))
                with (out/"browser-current.csv").open(newline="",encoding="utf-8") as f:rows=list(csv.DictReader(f))
                assert len(rows)==1 and rows[0]["region"]=="west" and int(rows[0]["time"])==2005 and float(rows[0]["value"])==16
                page.locator("#i-flow").click()
                wait(lambda:'"fixed_max": 25' in page.locator("#i-detail").inner_text())
                page.locator("#i-density").click()
                wait(lambda:'"retained_mass"' in page.locator("#i-detail").inner_text())
                doc=json.loads(page.locator("#i-document").input_value());doc["title"]="Verified local analysis"
                page.locator("#i-document").fill(json.dumps(doc))
                page.locator("#i-save").click()
                wait(lambda:page.locator("#i-title").inner_text()=="Verified local analysis" and page.locator("#i-status").inner_text().startswith("Linked query:"))
                page.locator("#i-reload").click()
                wait(lambda:page.locator("#i-title").inner_text()=="Verified local analysis" and page.locator("#i-status").inner_text().startswith("Linked query:"))
                assert not errors,errors
                assert all(u.startswith(base+"/") or u.startswith("blob:") for u in requests),requests
                assert file_sha(root/"project.json")==original
                browser.close()
            (out/"analysis-browser.txt").write_text("Actual Chromium: time comparison, region selection/filter, fixed legend and chart range, missing value, PNG, CSV agreement, flow/density inspection, validated edit/reload, loopback only, original film unchanged.\n",encoding="utf-8")
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
if __name__=="__main__":run()
