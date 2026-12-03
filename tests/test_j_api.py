from fastapi.testclient import TestClient
from aetheratlas.studio import create_app
from aetheratlas.cinema_demo import create_demo
from aetheratlas.project import file_sha

def test_local_cinema_frame_and_revision_boundary(tmp_path):
    root=tmp_path/"w";film,rev=create_demo(root,seconds=1)
    original=file_sha(root/"project.json")
    app=create_app(root,test_host="testserver")
    with TestClient(app) as c:
        h={"X-Atlas-Session":app.state.session}
        assert c.get("/cinema").status_code==200
        d=c.get("/api/cinema").json()
        assert d["exists"] and d["revision"]==rev
        q={"revision":rev,"frame":24,"profile":"low","format":"png","transparent":False}
        assert c.post("/api/cinema/frame",json=q).status_code==403
        assert c.post("/api/cinema/frame",json=q,headers={**h,"Origin":"http://foreign.invalid"}).status_code==403
        response=c.post("/api/cinema/frame",json=q,headers=h)
        assert response.status_code==200 and response.content.startswith(b"\x89PNG")
        data=c.post("/api/cinema/frame",json={**q,"format":"json"},headers=h).json()
        assert data["kind"]=="relief" and data["visible_pixels"]>0
        d["film"]["title"]="Changed"
        saved=c.put("/api/cinema",json={"film":d["film"],"revision":rev},headers=h)
        assert saved.status_code==200
        assert c.post("/api/cinema/frame",json=q,headers=h).status_code==409
    assert file_sha(root/"project.json")==original
