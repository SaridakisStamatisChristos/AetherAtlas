"""Natural Earth versioned local source packs, immutable raw bytes and normalized IDs."""
from pathlib import Path
import tempfile
import os
import shutil
from .project import canonical, atomic_write, git_blob, sha, file_sha, read_json, local_path, fail, MAX_DATA, MAX_FEATURES
from .geo import load_features, geometry, seam_parts
from shapely.geometry import mapping, MultiPolygon

COMMIT="f1890d9f152c896d250a77557a5751a93d494776"
REPO="https://github.com/nvkelso/natural-earth-vector"
CATALOG={
"ne_10m_admin_0_boundary_lines_land":"a4e4090820e0d95c23d55aefa6b5f1721552cc71",
"ne_10m_admin_0_countries":"5ebc66e25fc1af01edaebe9375c546655e04cf1e",
"ne_10m_coastline":"ff2cb1a203a39eff0d202302b72e234733dd9bdf",
"ne_10m_lakes":"e48ec603e0943b62f8c81960fb990bb6bab4a4a8",
"ne_10m_land":"2d76878175b8054acd9c5a52917ee9ea59a36fc5",
"ne_10m_populated_places":"376fb028c390a7a23213800ae4babaa6f534a0f3",
"ne_10m_rivers_lake_centerlines":"61a0d7137a6ff1113cc259525e7479c63d5fec86",
"ne_50m_admin_0_boundary_lines_land":"f2da10de881015c7182951b59a75b1e4e27356c6",
"ne_50m_admin_0_countries":"9d99f26dc470fcdbd08b062c813005acbdf73ccb",
"ne_50m_coastline":"4ead47f5323a3a71495a12442ba936c969b6fae2",
"ne_50m_lakes":"5ddced58279ea13ae5023929f135bb7ecfd12d95",
"ne_50m_land":"c412c52b5286ba727dcb7047ecd6080bcbeb8298",
"ne_50m_populated_places":"f692f6a1311569612a2d3fbb3554e97ec0bfe64c",
"ne_50m_rivers_lake_centerlines":"6f9d88ea3498448c7f29f458ce42a771a36bd6be"}
VIEWPOINT="Natural Earth default de facto depiction; not legal recognition or historical borders. Original attributes retained."

REPAIR_POLYGONS={"ne_10m_admin_0_countries","ne_10m_lakes"}
EMPTY_RIVERS={"ne_10m_rivers_lake_centerlines","ne_50m_rivers_lake_centerlines"}

def normalize(raw,name,diagnostics=None):
    """Normalize only authenticated catalog bytes (caller checks pinned blob).

    The original raw feature and all its attributes remain in the raw pack.
    Empty river records have no spatial representation. Polygon repairs are
    limited to the identified catalog entries and the existing area-preserving
    GEOS repair contract; every change is recorded and replayed on verification.
    """
    if not isinstance(raw,dict) or raw.get("type")!="FeatureCollection" or not isinstance(raw.get("features"),list):
        fail("expected pinned GeoJSON FeatureCollection")
    if len(raw["features"])>MAX_FEATURES:
        fail("pack feature cap exceeded")
    changes=[];features=[]
    for i,f in enumerate(raw["features"]):
        if not isinstance(f,dict) or f.get("type")!="Feature":
            fail("invalid pack feature")
        fid=f"{name}-{i:06d}"
        f={**f,"id":fid}
        g=f.get("geometry")
        if name in EMPTY_RIVERS and isinstance(g,dict) and g.get("type") in ("LineString","MultiLineString") and g.get("coordinates")==[]:
            changes.append({"feature_id":fid,"action":"omit-empty-geometry","source_index":i,
                            "raw_feature_sha256":sha(canonical(f)),"reason":"source contains no positions"})
            continue
        if name in REPAIR_POLYGONS:
            record={}
            try:
                fixed=geometry(g,repair_record=record)
            except Exception as exc:
                fail(f"{fid}: {exc}")
            if record:
                # The internal geometry may be longitude-unwrapped. Convert
                # only repaired features back to strict CRS84 seam components.
                cells=list(seam_parts(fixed))
                if not cells or any(c.geom_type!="Polygon" for c in cells):
                    fail(f"{fid}: repair has no valid polygonal CRS84 components")
                normalized=cells[0] if len(cells)==1 else MultiPolygon(cells)
                import json
                native=json.loads(canonical(mapping(normalized)))
                checked=geometry(native)
                if abs(checked.area-fixed.area)>max(1e-8,abs(fixed.area)*1e-10):
                    fail(f"{fid}: normalized repair changes planar QA area")
                f["geometry"]=native
                changes.append({"feature_id":fid,"source_index":i,"action":"area-preserving-polygon-repair",
                                "normalized_geometry_sha256":sha(canonical(native)),**record})
        features.append(f)
    if not features:
        fail("pack contains no spatial features after normalization")
    if diagnostics is not None:
        diagnostics.extend(changes)
    return canonical({**raw,"features":features})

def prepare(source,destination,names):
    source=Path(source).resolve();dest=Path(destination).resolve()
    names=sorted(set(names))
    if not names or any(n not in CATALOG for n in names):
        fail("select one or more names from the pinned pack catalog")
    if dest.exists():
        fail("pack destination already exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-pack-",dir=dest.parent))
    try:
        records=[]
        for name in names:
            src=local_path(source,name+".geojson")
            if src.stat().st_size>MAX_DATA:
                fail("pack source exceeds byte limit")
            raw=src.read_bytes()
            if git_blob(raw)!=CATALOG[name]:
                fail("Natural Earth pinned blob mismatch: "+name)
            raw_path="raw/"+name+".geojson"
            native_path="native/"+name+".geojson"
            atomic_write(stage/raw_path,raw)
            changes=[]
            normalized=normalize(read_json(stage/raw_path,MAX_DATA),name,changes)
            atomic_write(stage/native_path,normalized)
            fs,n=load_features(stage/native_path)
            records.append({"id":name,"raw":raw_path,"native":native_path,"git_blob":CATALOG[name],
                            "raw_sha256":sha(raw),"native_sha256":sha(normalized),"features":len(fs),"vertices":n,
                            "source":f"{REPO}/blob/{COMMIT}/geojson/{name}.geojson",
                            "license":"Public domain (Natural Earth)","viewpoint":VIEWPOINT,"normalization":changes})
        manifest={"schema_version":1,"version":"5.1.2","commit":COMMIT,"records":records}
        atomic_write(stage/"pack.json",canonical(manifest))
        verify(stage)
        if dest.exists():
            fail("pack destination appeared during preparation")
        os.rename(stage,dest)
        return manifest
    finally:
        if stage.exists():
            shutil.rmtree(stage)

def verify(root):
    root=Path(root).resolve()
    m=read_json(local_path(root,"pack.json"))
    if not isinstance(m,dict) or set(m)!={"schema_version","version","commit","records"} or m["schema_version"]!=1 or m["version"]!="5.1.2" or m["commit"]!=COMMIT or not isinstance(m["records"],list) or not m["records"]:
        fail("invalid pack manifest")
    ids=set()
    for rec in m["records"]:
        if not isinstance(rec,dict):
            fail("invalid pack record")
        name=rec.get("id")
        if name not in CATALOG or name in ids:
            fail("unknown or duplicate pack entry")
        ids.add(name)
        raw="raw/"+name+".geojson";native="native/"+name+".geojson"
        if rec.get("raw")!=raw or rec.get("native")!=native or rec.get("git_blob")!=CATALOG[name] or rec.get("source")!=f"{REPO}/blob/{COMMIT}/geojson/{name}.geojson" or rec.get("license")!="Public domain (Natural Earth)" or rec.get("viewpoint")!=VIEWPOINT:
            fail("pack identity or provenance mismatch")
        src=local_path(root,raw);dst=local_path(root,native)
        if src.stat().st_size>MAX_DATA or dst.stat().st_size>MAX_DATA:
            fail("pack file byte limit exceeded")
        if git_blob(src.read_bytes())!=CATALOG[name] or file_sha(src)!=rec.get("raw_sha256") or file_sha(dst)!=rec.get("native_sha256"):
            fail("pack checksum mismatch")
        changes=[]
        if sha(normalize(read_json(src,MAX_DATA),name,changes))!=rec["native_sha256"]:
            fail("pack normalized content differs from pinned source")
        if rec.get("normalization",[])!=changes:
            fail("pack normalization ledger differs from pinned source")
        fs,n=load_features(dst)
        if rec.get("features")!=len(fs) or rec.get("vertices")!=n:
            fail("pack feature inventory mismatch")
    return m

def install(root,workspace,name,scene_id):
    """Add source, dataset and geometry layer in one project transaction."""
    from .workspace import Workspace
    w=Workspace(workspace)
    rec=next((x for x in verify(root)["records"] if x["id"]==name),None)
    if rec is None:
        fail("pack entry not found")
    data=local_path(Path(root).resolve(),rec["native"]).read_bytes()
    if sha(data)!=rec["native_sha256"]:
        fail("pack changed before import")
    with w.lock:
        a,rev=w.snapshot();doc=a.project.model_dump(mode="json")
        scene=next((s for s in doc["scenes"] if s["id"]==scene_id),None)
        if scene is None or any(d["id"]==name for d in doc["datasets"]):
            fail("unknown scene or duplicate pack dataset")
        source_id=name+"-source"
        role="modern-basemap" if not "admin_" in name else "thematic"
        if any(s["id"]==source_id for s in doc["sources"]):
            fail("pack source ID collision")
        path="datasets/"+rec["native_sha256"]+".geojson"
        dest=local_path(w.root,path,exists=False)
        created=not dest.exists()
        if created:
            atomic_write(dest,data,overwrite=False)
        elif file_sha(dest)!=rec["native_sha256"]:
            fail("pack dataset hash collision")
        try:
            doc["sources"].append({"id":source_id,"title":"Natural Earth 5.1.2 / "+name,"rights":rec["license"],"locator":rec["source"],"author":"Natural Earth","notes":rec["viewpoint"]+f" Normalized records: {len(rec.get('normalization',[]))}; original bytes and repair ledger retained in source pack."})
            doc["datasets"].append({"id":name,"path":path,"sha256":rec["native_sha256"],"source_ids":[source_id],"role":role})
            if name.endswith("_land") and "boundary" not in name:
                # Explicit land-pack installation replaces lower-resolution land
                # visibility, not its stored data. Avoid showing obsolete coast
                # contours underneath the high-resolution land geometry.
                for layer in scene["layers"]:
                    ds=layer.get("dataset") or ""
                    if layer["type"]=="geometry" and (ds=="base" or (ds.startswith(("ne_50m_","ne_10m_")) and ds.endswith("_land") and "boundary" not in ds)):
                        layer["visible"]=False
            label=("Modern admin · default de facto viewpoint" if "admin_0" in name else name)
            scene["layers"].append({"id":name,"type":"geometry","dataset":name,"role":role,"status":"documented","label":label,"source_ids":[source_id]})
            return w.save(doc,rev)
        except Exception:
            if created:
                dest.unlink(missing_ok=True)
            raise
