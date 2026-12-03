import json
import pytest
from fastapi.testclient import TestClient

from aetheratlas.demo import create_example
from aetheratlas.studio import create_app


def test_local_boundary_and_edit(tmp_path):
    root=create_example(tmp_path/"atlas",seconds=1)
    app=create_app(root,test_host="testserver")
    with TestClient(app) as c:
        assert c.get("/",headers={"host":"evil.example"}).status_code==403
        assert c.get("/",headers={"origin":"http://evil.example"}).status_code==403
        assert c.get("/").status_code==200
        payload=c.get("/api/project").json()
        doc=payload["project"]
        old=payload["revision"]
        doc["title"]="Test <script> Αθήνα"
        assert c.put("/api/project",json={"project":doc,"revision":old}).status_code==403
        headers={"X-Atlas-Session":app.state.session}
        r=c.put("/api/project",json={"project":doc,"revision":old},headers=headers)
        assert r.status_code==200,r.text
        new=r.json()["revision"]
        assert c.put("/api/project",json={"project":doc,"revision":old},headers=headers).status_code==409
        assert c.get("/api/preview",params={"frame":0,"revision":old}).status_code==409
        r=c.get("/api/preview",params={"frame":0,"revision":new})
        assert r.status_code==200 and r.content.startswith(b"\x89PNG")
        svg=c.get("/api/still",params={"frame":0,"revision":new,"format":"svg"})
        assert b"&lt;script&gt;" in svg.content and b"<script>" not in svg.content
        assert c.get("/api/pick",params={"frame":0,"revision":new,"x":480,"y":270}).status_code==200
        assert c.get("/api/project").json()["project"]["title"]=="Test <script> Αθήνα"
