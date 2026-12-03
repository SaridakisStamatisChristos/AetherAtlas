from fastapi.testclient import TestClient
from aetheratlas.studio import create_app
from aetheratlas.demo import create_example
from aetheratlas.project import file_sha

def test_analysis_local_boundary_and_linked_output(tmp_path):
    root=create_example(tmp_path/"w",seconds=1);before=file_sha(root/"project.json")
    app=create_app(root,test_host="testserver")
    with TestClient(app) as c:
        h={"X-Atlas-Session":app.state.session}
        assert c.get("/analysis").status_code==200
        assert c.get("/api/analysis").json()=={"exists":False}
        assert c.post("/api/analysis/demo",json={}).status_code==403
        assert c.post("/api/analysis/demo",json={},headers={**h,"Origin":"http://bad.example"}).status_code==403
        v=c.post("/api/analysis/demo",json={},headers=h)
        assert v.status_code==200
        rev=v.json()["revision"];doc=v.json()["document"]
        q={"revision":rev,"query":{"time":2005,"compare_time":2010,"regions":["west"],"selected":"west"}}
        a=c.post("/api/analysis/query",json=q,headers=h)
        assert a.status_code==200 and a.json()["rows"][0]["value"]==16
        fig=c.post("/api/analysis/figure",json={**q,"format":"png"},headers=h)
        assert fig.status_code==200 and fig.content.startswith(b"\x89PNG")
        data=c.post("/api/analysis/figure",json={**q,"format":"csv"},headers=h)
        assert data.status_code==200 and b"west,2005,20.0,1250.0,16.0" in data.content
        doc["title"]="Changed"
        assert c.put("/api/analysis",json={"document":doc,"revision":rev},headers=h).status_code==200
        assert c.post("/api/analysis/query",json=q,headers=h).status_code==409
    assert file_sha(root/"project.json")==before
