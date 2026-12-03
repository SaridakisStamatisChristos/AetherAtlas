"""Revision-checked local historical lab, immutable scan originals and offline packs."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile
import threading
import shutil
import zipfile
import json
from .project import canonical,sha,file_sha,atomic_write,local_path,read_json,unique_pairs,fail,MAX_JSON,MAX_DATA,AtlasError
from .workspace import RevisionConflict
from .evidence import Lab,EvidenceGraph
from .digitize import Scan,probe_scan,scan_preview,MAX_SCAN_BYTES

LAB_DIR="history-lab"
PACK_LIMIT=MAX_DATA+3*MAX_JSON

def decode(raw):
    try:
        return json.loads(raw.decode("utf-8"),object_pairs_hook=unique_pairs,parse_constant=lambda v:fail("nonfinite JSON value"))
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:
        raise AtlasError(f"invalid historical JSON: {exc}") from exc

class LabStore:
    """One local writer process; independent of the film's workspace revision."""
    def __init__(self,workspace):
        self.workspace=Path(workspace).resolve()
        if not self.workspace.is_dir():
            fail("historical lab requires an existing workspace directory")
        self.root=local_path(self.workspace,LAB_DIR+"/lab.json",exists=False).parent
        self.lock=threading.RLock()

    def exists(self):
        return local_path(self.root,"lab.json",exists=False).is_file()

    def init(self,doc=None):
        with self.lock:
            if self.exists():
                fail("history lab already exists")
            lab=Lab.model_validate({} if doc is None else doc.model_dump(mode="json") if isinstance(doc,Lab) else doc)
            self.validate_assets(lab)
            data=canonical(lab)
            if len(data)>MAX_JSON:
                fail("historical lab JSON exceeds budget")
            atomic_write(local_path(self.root,"lab.json",exists=False),data,overwrite=False)
            return lab,sha(data)

    def validate_assets(self,lab):
        sizes={}
        for s in lab.scans:
            path=local_path(self.root,s.path)
            size=path.stat().st_size
            if not 0<size<=MAX_SCAN_BYTES:
                fail("invalid original scan byte size")
            if s.path not in sizes:
                sizes[s.path]=size
                if sum(sizes.values())>MAX_DATA:
                    fail("total original scan budget exceeded")
            raw=path.read_bytes()
            if sha(raw)!=s.sha256 or probe_scan(raw)!=(s.format,s.width,s.height):
                fail("original scan hash or dimensions mismatch: "+s.id)

    def snapshot(self):
        with self.lock:
            path=local_path(self.root,"lab.json")
            if path.stat().st_size>MAX_JSON:
                fail("historical lab JSON exceeds budget")
            raw=path.read_bytes()
            if len(raw)>MAX_JSON:
                fail("historical lab JSON grew beyond budget")
            lab=Lab.model_validate(decode(raw))
            self.validate_assets(lab)
            return lab,sha(raw)

    def _save(self,doc,expected,*,append_resolution=False):
        with self.lock:
            old,rev=self.snapshot()
            if expected!=rev:
                raise RevisionConflict("stale historical lab revision")
            lab=Lab.model_validate(doc.model_dump(mode="json") if isinstance(doc,Lab) else doc)
            if not append_resolution and old.resolutions!=lab.resolutions:
                fail("confirmed resolutions are append-only; use explicit confirmation")
            if append_resolution and (len(lab.resolutions)!=len(old.resolutions)+1 or lab.resolutions[:-1]!=old.resolutions):
                fail("invalid resolution append")
            self.validate_assets(lab)
            data=canonical(lab)
            if len(data)>MAX_JSON:
                fail("historical lab JSON exceeds budget")
            path=local_path(self.root,"lab.json")
            previous=path.read_bytes()
            if sha(previous)!=expected:
                raise RevisionConflict("historical lab changed during validation")
            atomic_write(local_path(self.root,"lab.last-good.json",exists=False),previous)
            atomic_write(path,data)
            return lab,sha(data)

    def save(self,doc,expected):
        return self._save(doc,expected)

    def confirm(self,query,place_id,alias_id,candidate_sha256,rationale,id,expected):
        with self.lock:
            lab,rev=self.snapshot()
            if rev!=expected:
                raise RevisionConflict("stale historical lab revision")
            return self._save(lab.add_resolution(query,place_id,alias_id,candidate_sha256,rationale,id),rev,append_resolution=True)

    def digitize(self,region,tolerance,expected):
        with self.lock:
            lab,rev=self.snapshot()
            if rev!=expected:
                raise RevisionConflict("stale historical lab revision")
            return self.save(lab.edit_region(region,tolerance),rev)

    def import_scan(self,raw,*,id,title,source_id,rights_attestation,rights_confirmed,expected):
        with self.lock:
            lab,rev=self.snapshot()
            if rev!=expected:
                raise RevisionConflict("stale historical lab revision")
            if id in {s.id for s in lab.scans} or source_id not in {s.id for s in lab.sources}:
                fail("duplicate scan ID or unknown source")
            fmt,w,h=probe_scan(raw)
            scan=Scan(id=id,title=title,source_id=source_id,rights_attestation=rights_attestation,
                      rights_confirmed=rights_confirmed,sha256=sha(raw),format=fmt,width=w,height=h)
            target=local_path(self.root,scan.path,exists=False)
            created=not target.exists()
            if created:
                atomic_write(target,raw,overwrite=False)
            elif file_sha(target)!=scan.sha256:
                fail("scan content-address collision")
            try:
                doc=lab.model_dump(mode="json")
                doc["scans"].append(scan.model_dump(mode="json"))
                return self.save(doc,rev)
            except Exception:
                if created:
                    target.unlink(missing_ok=True)
                raise

    def preview(self,id):
        lab,_=self.snapshot()
        scan=next((s for s in lab.scans if s.id==id),None)
        if scan is None:
            fail("unknown scan")
        raw=local_path(self.root,scan.path).read_bytes()
        if sha(raw)!=scan.sha256:
            fail("original scan changed during preview")
        return scan_preview(raw)

def export_pack(workspace,out):
    store=LabStore(workspace)
    lab,revision=store.snapshot()
    output=Path(out).resolve()
    if output.exists():
        fail("historical pack destination exists")
    content={"lab.json":canonical(lab),"audit.json":canonical(EvidenceGraph(lab).audit())}
    if any(len(raw)>MAX_JSON for raw in content.values()):
        fail("historical lab or audit exceeds replay JSON budget")
    records={}
    for path,raw in content.items():
        records[path]={"sha256":sha(raw),"bytes":len(raw)}
    scan_paths={}
    for scan in lab.scans:
        scan_paths[scan.path]=scan.sha256
    for path,digest in sorted(scan_paths.items()):
        src=local_path(store.root,path)
        records[path]={"sha256":digest,"bytes":src.stat().st_size}
    if sum(r["bytes"] for r in records.values())>PACK_LIMIT:
        fail("historical pack size exceeds cap")
    manifest={"schema_version":1,"format":"aetheratlas-history-pack","lab_sha256":sha(content["lab.json"]),
              "files":records,"source_inventory":[s.model_dump(mode="json") for s in sorted(lab.sources,key=lambda s:s.id)],
              "scan_rights":[{"scan_id":s.id,"path":s.path,"source_id":s.source_id,"rights_attestation":s.rights_attestation,"rights_confirmed":s.rights_confirmed} for s in sorted(lab.scans,key=lambda s:s.id)],
              "qualification":"Source declarations and user-attested scan rights; no automatic rights or historical truth certification."}
    raw_manifest=canonical(manifest)
    if len(raw_manifest)>MAX_JSON:
        fail("historical pack manifest exceeds budget")
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".atlas-history-",dir=output.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            def info(name):
                i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
                i.compress_type=zipfile.ZIP_DEFLATED
                i.create_system=0
                i.external_attr=0o600<<16
                return i
            z.writestr(info("manifest.json"),raw_manifest)
            for path,rec in sorted(records.items()):
                if path in content:
                    z.writestr(info(path),content[path])
                    continue
                count=0;digest=hashlib.sha256()
                with local_path(store.root,path).open("rb") as src,z.open(info(path),"w") as dest:
                    for part in iter(lambda:src.read(1024*1024),b""):
                        count+=len(part)
                        if count>MAX_SCAN_BYTES:
                            fail("scan grew beyond byte cap during packaging")
                        digest.update(part);dest.write(part)
                if count!=rec["bytes"] or digest.hexdigest()!=rec["sha256"]:
                    fail("scan changed during historical pack export")
        if file_sha(local_path(store.root,"lab.json"))!=revision:
            raise RevisionConflict("historical lab changed during packaging")
        os.link(tmp,output)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return manifest

def replay_pack(pack,workspace):
    """Validate all paths, members, bytes, original rights and lab before publication.

    Existing workspace project and its film data are never modified. The
    destination must be an existing workspace with no historical lab.
    """
    store=LabStore(workspace)
    if store.root.exists():
        fail("historical replay refuses to overwrite an existing lab directory")
    archive=Path(pack)
    if archive.stat().st_size>PACK_LIMIT+MAX_JSON:
        fail("historical archive exceeds byte cap")
    stage=Path(tempfile.mkdtemp(prefix=".history-replay-",dir=store.workspace))
    try:
        with zipfile.ZipFile(archive) as z:
            infos=z.infolist()
            if len(infos)>70 or len({i.filename for i in infos})!=len(infos):
                fail("historical archive member count or duplicate paths")
            if any(i.is_dir() or i.flag_bits&1 or i.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) or (i.external_attr>>16)&0o170000 not in (0,0o100000) for i in infos):
                fail("historical archive contains unsupported member")
            by_name={i.filename:i for i in infos}
            mi=by_name.get("manifest.json")
            if mi is None or mi.file_size>MAX_JSON or sum(i.file_size for i in infos)>PACK_LIMIT+MAX_JSON:
                fail("historical archive manifest or uncompressed budget invalid")
            manifest=decode(z.read(mi))
            if not isinstance(manifest,dict) or set(manifest)!={"schema_version","format","lab_sha256","files","source_inventory","scan_rights","qualification"} or manifest["schema_version"]!=1 or manifest["format"]!="aetheratlas-history-pack":
                fail("unknown historical pack format")
            records=manifest["files"]
            if not isinstance(records,dict) or not {"lab.json","audit.json"}<=records.keys() or set(by_name)!=set(records)|{"manifest.json"}:
                fail("historical pack inventory mismatch")
            import re
            for name,record in sorted(records.items()):
                cap=MAX_JSON if name in ("lab.json","audit.json") else MAX_SCAN_BYTES
                if name not in ("lab.json","audit.json") and not re.fullmatch(r"scans/[a-f0-9]{64}\.(png|jpg|tif)",name):
                    fail("unexpected historical pack path")
                if not isinstance(record,dict) or set(record)!={"sha256","bytes"} or type(record["bytes"]) is not int or record["bytes"]!=by_name[name].file_size or not 0<record["bytes"]<=cap:
                    fail("historical pack member size mismatch")
                dest=local_path(stage,name,exists=False)
                dest.parent.mkdir(parents=True,exist_ok=True)
                count=0;digest=hashlib.sha256()
                with z.open(by_name[name]) as src,dest.open("xb") as target:
                    for data in iter(lambda:src.read(1024*1024),b""):
                        count+=len(data)
                        if count>cap:
                            fail("historical member exceeded declared budget")
                        digest.update(data);target.write(data)
                if count!=record["bytes"] or digest.hexdigest()!=record["sha256"]:
                    fail("historical pack member checksum mismatch")
        lab=Lab.model_validate(read_json(stage/"lab.json"))
        if sha(canonical(lab))!=manifest["lab_sha256"] or manifest["files"]["lab.json"]["sha256"]!=manifest["lab_sha256"]:
            fail("historical lab canonical checksum mismatch")
        if set(records)!={"lab.json","audit.json",*(s.path for s in lab.scans)}:
            fail("historical pack references or extra originals mismatch")
        if manifest["source_inventory"]!=[s.model_dump(mode="json") for s in sorted(lab.sources,key=lambda s:s.id)]:
            fail("historical pack source inventory mismatch")
        if manifest["scan_rights"]!=[{"scan_id":s.id,"path":s.path,"source_id":s.source_id,"rights_attestation":s.rights_attestation,"rights_confirmed":s.rights_confirmed} for s in sorted(lab.scans,key=lambda s:s.id)]:
            fail("historical pack rights inventory mismatch")
        # Use the same asset validator, but against the unpublished stage.
        staged=LabStore(workspace);staged.root=stage
        staged.validate_assets(lab)
        if canonical(EvidenceGraph(lab).audit())!=(stage/"audit.json").read_bytes():
            fail("historical pack audit does not reproduce")
        # An existing lab is not replaced. This assumes one local writer;
        # external processes can race a directory rename on POSIX.
        if store.root.exists():
            fail("historical lab appeared during replay")
        os.rename(stage,store.root)
        return manifest
    except (zipfile.BadZipFile,RuntimeError) as exc:
        raise AtlasError(f"invalid historical archive: {exc}") from exc
    finally:
        if stage.exists():
            shutil.rmtree(stage)

def migrate_project(workspace):
    """Import v1 event and version records without modifying the film."""
    from .scene import Atlas
    from .chronology import legacy_interval,legacy_occurrence
    from .geo import normalize_altitude
    atlas=Atlas(workspace)
    p=atlas.project
    nodes=[];assertions=[];seen=set()
    raw_features={}
    def fid(prefix,*args):
        return prefix+"-"+sha(canonical(list(args)))[:24]
    for scene in p.scenes:
        for event in scene.events:
            id=fid("event",scene.id,event.id)
            t=legacy_occurrence(event.year).model_dump(mode="json")
            nodes.append({"id":id,"kind":"event","title":event.title,"temporal":t,"status":event.status,"source_ids":event.source_ids,
                          "coordinates":event.coordinates,"notes":event.notes,
                          "legacy_ref":{"project_sha256":atlas.project_hash,"scene":scene.id,"event":event.id}})
            assertions.append({"id":fid("claim",id),"view_id":"v1","subject":id,"relation":"v1-record","literal":event.id,
                               "temporal":t,"source_ids":event.source_ids,"status":event.status,"notes":"Year-only migration; calendar unspecified."})
        for layer in scene.layers:
            for v in layer.versions:
                id=fid("region",scene.id,layer.id,v.version_id)
                if id in seen:
                    continue
                seen.add(id)
                if v.dataset not in raw_features:
                    ds=atlas.datasets[v.dataset]
                    doc=read_json(local_path(atlas.root,ds.path),MAX_DATA)
                    raw_features[v.dataset]={str(f.get("id")):f["geometry"] for f in doc["features"]}
                raw=raw_features[v.dataset].get(v.feature_id)
                if raw is None:
                    fail("migration requires stable original region feature ID")
                raw,_=normalize_altitude(raw)
                t=legacy_interval(v.valid_from,v.valid_to).model_dump(mode="json")
                nodes.append({"id":id,"kind":"region-version","title":v.entity_id+" / "+v.version_id,"temporal":t,"status":v.status,
                              "confidence":v.confidence,"source_ids":sorted(set(v.source_ids+atlas.datasets[v.dataset].source_ids)),
                              "region_geometry":raw,"notes":v.notes,
                              "legacy_ref":{"project_sha256":atlas.project_hash,"scene":scene.id,"layer":layer.id,"entity":v.entity_id,"version":v.version_id,"dataset":v.dataset,"feature":v.feature_id}})
                assertions.append({"id":fid("claim",id),"view_id":"v1","subject":id,"relation":"v1-region-version","literal":v.version_id,
                                   "temporal":t,"source_ids":v.source_ids,"status":v.status,"confidence":v.confidence,
                                   "dispute_group":v.claim_group,"notes":"Unchanged half-open astronomical-year interval."})
    lab=Lab.model_validate({"id":"migrated-v1","title":"Migrated v1 historical records","coverage_note":"Only explicit v1 historical records are migrated. Modern basemap is not historical evidence. Film and original year semantics unchanged.",
                            "sources":[s.model_dump(mode="json") for s in p.sources],"nodes":nodes,"views":[{"id":"v1","title":"Original v1 records"}],"assertions":assertions})
    return LabStore(workspace).init(lab)
