import json
import pytest
from aetheratlas.topojson import decode_topology
from aetheratlas.geo import geometry
from aetheratlas.project import AtlasError

def topology():
    return {"type":"Topology","transform":{"scale":[.1,.1],"translate":[0,0]},
       "arcs":[[[0,0],[10,0],[0,10]],[[10,10],[-10,0],[0,-10]],[[10,0],[10,0],[0,10],[-10,0]],[[2,2],[0,4],[4,0],[0,-4],[-4,0]]],
       "objects":{"areas":{"type":"GeometryCollection","geometries":[
         {"type":"Polygon","id":"west","arcs":[[0,1],[3]]},
         {"type":"Polygon","id":"east","arcs":[[2,-1]]}]}}}

def test_topology_shared_reversed_arc_and_hole():
    # Separate the shared edge to make the chain reference explicit.
    d=topology()
    d["arcs"]=[[[0,0],[10,0]],[[10,0],[0,10]],[[10,10],[-10,0],[0,-10]],[[10,0],[10,0],[0,10],[-10,0]],[[2,2],[0,4],[4,0],[0,-4],[-4,0]]]
    d["objects"]["areas"]["geometries"][0]["arcs"]=[[0,1,2],[4]]
    d["objects"]["areas"]["geometries"][1]["arcs"]=[[3,-2]]
    f=decode_topology(d,"areas")["features"]
    a,b=[geometry(x["geometry"]) for x in f]
    assert a.area==pytest.approx(.84)
    assert b.area==pytest.approx(1)
    assert a.intersection(b).length==pytest.approx(1)
    assert a.intersection(b).area==0
    assert len(a.interiors)==1

@pytest.mark.parametrize("change",["bad-index","bad-crs","bad-scale","bad-join"])
def test_topology_malformed(change):
    d=topology()
    if change=="bad-index":d["objects"]["areas"]["geometries"][0]["arcs"]=[[999]]
    if change=="bad-crs":d["crs"]={"type":"name","properties":{"name":"EPSG:3857"}}
    if change=="bad-scale":d["transform"]["scale"]=[0,.1]
    if change=="bad-join":d["arcs"][1][0]=[11,10]
    with pytest.raises(AtlasError):
        decode_topology(d,"areas")

def test_pack_tamper_and_install(tmp_path,monkeypatch):
    from aetheratlas import packs
    from aetheratlas.project import git_blob
    from aetheratlas.demo import create_example
    from aetheratlas.scene import Atlas
    src=tmp_path/"source";src.mkdir()
    name="ne_50m_coastline"
    data=json.dumps({"type":"FeatureCollection","features":[{"type":"Feature","properties":{"name":"fixture"},"geometry":{"type":"LineString","coordinates":[[20,35],[21,36]]}}]}).encode()
    (src/(name+".geojson")).write_bytes(data)
    monkeypatch.setitem(packs.CATALOG,name,git_blob(data))
    dest=tmp_path/"pack"
    packs.prepare(src,dest,[name])
    root=create_example(tmp_path/"workspace",seconds=1)
    a,_=packs.install(dest,root,name,"opening")
    assert a.compile(0,"draft").display.svg()==Atlas(root).compile(0,"draft").display.svg()
    assert any(d.id==name for d in a.project.datasets)
    p=dest/"native"/(name+".geojson")
    p.write_bytes(p.read_bytes()+b" ")
    with pytest.raises(AtlasError,match="checksum"):
        packs.verify(dest)
