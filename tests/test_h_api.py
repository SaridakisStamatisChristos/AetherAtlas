import base64
from io import BytesIO
from PIL import Image
from fastapi.testclient import TestClient
from aetheratlas.studio import create_app
from aetheratlas.demo import create_example
from aetheratlas.history_demo import create_history_demo,demo_query
from aetheratlas.project import file_sha

def test_local_history_api_boundary_and_independent_revision(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    original=file_sha(root/"project.json")
    app=create_app(root,test_host="testserver")
    with TestClient(app) as c:
        headers={"X-Atlas-Session":app.state.session}
        assert c.get("/history").status_code==200
        assert c.get("/api/history").json()=={"exists":False}
        assert c.post("/api/history/init",json={"migrate":False}).status_code==403
        assert c.post("/api/history/init",json={"migrate":False},headers={**headers,"Origin":"http://bad.example"}).status_code==403
        r=c.post("/api/history/init",json={"migrate":False},headers=headers)
        assert r.status_code==200
        lab=r.json()["lab"];rev=r.json()["revision"]
        lab["sources"].append({"id":"fixture","title":"Synthetic fixture","rights":"Original","locator":"test"})
        r=c.put("/api/history",json={"lab":lab,"revision":rev},headers=headers)
        assert r.status_code==200
        assert c.put("/api/history",json={"lab":lab,"revision":rev},headers=headers).status_code==409
        rev=r.json()["revision"]
        out=BytesIO();Image.new("RGB",(100,80),"white").save(out,format="PNG")
        data={"base64":base64.b64encode(out.getvalue()).decode("ascii"),"id":"scan","title":"Scan","source_id":"fixture",
              "rights_attestation":"Original test fixture","rights_confirmed":False,"revision":rev}
        assert c.post("/api/history/scan",json=data,headers=headers).status_code==422
        r=c.post("/api/history/scan",json={**data,"rights_confirmed":True},headers=headers)
        assert r.status_code==200
        rev=r.json()["revision"]
        assert c.get("/api/history/scan/scan",params={"revision":rev}).headers["content-type"]=="image/png"
        assert c.post("/api/history/fit",json={"id":"scan","revision":rev},headers=headers).status_code==422
        assert c.get("/api/history/audit",params={"revision":rev}).status_code==200
    assert file_sha(root/"project.json")==original

def test_actual_query_comparison_api(tmp_path):
    root=tmp_path/"demo";create_history_demo(root)
    app=create_app(root,test_host="testserver")
    with TestClient(app) as c:
        rev=c.get("/api/history").json()["revision"]
        headers={"X-Atlas-Session":app.state.session}
        q={"query":demo_query(),"revision":rev}
        report=c.post("/api/history/query",json=q,headers=headers)
        assert report.status_code==200 and len(report.json()["views"])==2
        image=c.post("/api/history/view",json={**q,"format":"png"},headers=headers)
        assert image.status_code==200 and image.content.startswith(b"\x89PNG")
