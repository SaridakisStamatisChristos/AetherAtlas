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


def test_catalog_empty_river_records_are_logged_not_silently_removed(tmp_path,monkeypatch):
    from aetheratlas import packs
    from aetheratlas.project import git_blob,canonical
    name="ne_50m_rivers_lake_centerlines"
    src=tmp_path/"source";src.mkdir()
    raw={"type":"FeatureCollection","features":[
        {"type":"Feature","properties":{"name":"empty record"},"geometry":{"type":"MultiLineString","coordinates":[]}},
        {"type":"Feature","properties":{"name":"river"},"geometry":{"type":"LineString","coordinates":[[20,35],[21,36]]}}]}
    data=canonical(raw);(src/(name+".geojson")).write_bytes(data)
    monkeypatch.setitem(packs.CATALOG,name,git_blob(data))
    dest=tmp_path/"pack";manifest=packs.prepare(src,dest,[name])
    rec=manifest["records"][0]
    assert rec["features"]==1 and len(rec["normalization"])==1
    assert rec["normalization"][0]["source_index"]==0
    assert rec["normalization"][0]["action"]=="omit-empty-geometry"
    assert (dest/rec["raw"]).read_bytes()==data
    assert packs.verify(dest)==manifest
    manifest["records"][0]["normalization"]=[]
    (dest/"pack.json").write_bytes(canonical(manifest))
    with pytest.raises(AtlasError,match="normalization ledger"):
        packs.verify(dest)

def test_catalog_polygon_spike_repair_preserves_area_and_generic_rejection(tmp_path,monkeypatch):
    from aetheratlas import packs
    from aetheratlas.project import git_blob,canonical
    from aetheratlas.geo import load_features
    name="ne_10m_lakes"
    spike={"type":"Polygon","coordinates":[[[0,0],[2,0],[2,2],[1,2],[1,3],[1,2],[0,2],[0,0]]]}
    with pytest.raises(AtlasError,match="invalid geometry"):
        geometry(spike)
    raw={"type":"FeatureCollection","features":[{"type":"Feature","properties":{"name":"spike"},"geometry":spike}]}
    src=tmp_path/"source";src.mkdir()
    data=canonical(raw);(src/(name+".geojson")).write_bytes(data)
    monkeypatch.setitem(packs.CATALOG,name,git_blob(data))
    dest=tmp_path/"pack";rec=packs.prepare(src,dest,[name])["records"][0]
    assert len(rec["normalization"])==1
    assert rec["normalization"][0]["action"]=="area-preserving-polygon-repair"
    assert rec["normalization"][0]["planar_degree2_area_delta"]==pytest.approx(0)
    assert (dest/rec["raw"]).read_bytes()==data
    fs,_=load_features(dest/rec["native"])
    assert next(iter(fs.values())).geometry.area==pytest.approx(4)
    assert packs.verify(dest)["records"][0]==rec

def test_catalog_rejects_materially_changed_polygon():
    from aetheratlas import packs
    bow={"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":
        {"type":"Polygon","coordinates":[[[0,0],[2,2],[0,2],[2,0],[0,0]]]}}]}
    with pytest.raises(AtlasError,match="materially change"):
        packs.normalize(bow,"ne_10m_lakes",[])
