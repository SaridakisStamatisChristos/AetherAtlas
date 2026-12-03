"""Safe project revisions, explicit imports and portable workspace packaging."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import threading
import tempfile
import hashlib
import zipfile
from pathlib import Path

from .project import AtlasError, MAX_DATA, MAX_JSON, Project, atomic_write, canonical, fail, file_sha, local_path, read_json, sha, unique_pairs, validate_data_files
from .scene import Atlas
from .geo import load_features


class RevisionConflict(AtlasError):
    pass


class Workspace:
    """One local workspace. Optimistic revision tokens and atomic write + last-good backup."""
    def __init__(self,root):
        self.root=Path(root).resolve()
        if self.root.is_file():
            self.root=self.root.parent
        self.lock=threading.RLock()
        self.atlas=Atlas(self.root)
        self.raw_hash=file_sha(local_path(self.root,"project.json"))
        self.data_stamp=self.stamp(self.atlas)

    def stamp(self,atlas):
        files=[d.path for d in atlas.project.datasets]
        if atlas.project.narration:
            files.append(atlas.project.narration)
        result=[]
        for name in sorted(set(files)):
            path=local_path(self.root,name)
            st=path.stat()
            result.append((name,str(path.resolve()),st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino))
        return tuple(result)

    def snapshot(self,*,verify_content=False):
        with self.lock:
            self.refresh(verify_content=verify_content)
            return self.atlas,self.raw_hash

    def refresh(self,*,verify_content=False):
        actual=file_sha(local_path(self.root,"project.json"))
        if actual!=self.raw_hash:
            fresh=Atlas(self.root)
            self.atlas=fresh
            self.raw_hash=actual
            self.data_stamp=self.stamp(fresh)
        else:
            stamp=self.stamp(self.atlas)
            if verify_content or stamp!=self.data_stamp:
                validate_data_files(self.root,self.atlas.project)
                self.data_stamp=stamp

    def save(self,value,expected):
        with self.lock:
            self.refresh()
            if expected!=self.raw_hash:
                raise RevisionConflict("stale revision: reload before writing")
            new=Atlas(self.root,value)
            data=canonical(new.project)
            if len(data)>MAX_JSON:
                fail("canonical project exceeds JSON byte limit")
            stamp=self.stamp(new)
            previous=local_path(self.root,"project.json").read_bytes()
            # Detect changes made by another editor during validation.
            if file_sha(local_path(self.root,"project.json"))!=expected:
                raise RevisionConflict("workspace changed during validation")
            backup=local_path(self.root,"project.last-good.json",exists=False)
            atomic_write(backup,previous)
            atomic_write(local_path(self.root,"project.json"),data)
            self.atlas=new
            self.raw_hash=sha(data)
            self.data_stamp=stamp
            return self.atlas,self.raw_hash

    def import_geojson(self,data,dataset_id,source_id,role,expected):
        if len(data)>MAX_DATA:
            fail("import byte cap exceeded")
        if not isinstance(data,bytes):
            fail("import must be bytes")
        with self.lock:
            atlas,rev=self.snapshot()
            if rev!=expected:
                raise RevisionConflict("stale revision")
            digest=sha(data)
            rel="datasets/"+digest+".geojson"
            target=local_path(self.root,rel,exists=False)
            created=not target.exists()
            if created:
                atomic_write(target,data,overwrite=False)
            elif file_sha(target)!=digest:
                fail("content-addressed dataset collision")
            try:
                load_features(target)
                doc=atlas.project.model_dump(mode="json")
                doc["datasets"].append({"id":dataset_id,"path":rel,"sha256":digest,"source_ids":[source_id],"role":role})
                return self.save(doc,expected)
            except Exception:
                if created:
                    target.unlink(missing_ok=True)
                raise

    def import_srt(self,raw,source_id,expected,*,replace=False):
        from .subtitles import import_captions
        with self.lock:
            atlas,rev=self.snapshot()
            if rev!=expected:
                raise RevisionConflict("stale revision")
            edited=import_captions(atlas.project,raw,source_id,replace=replace)
            return self.save(edited.model_dump(mode="json"),rev)

    def import_csv(self,raw,scene_id,layer_id,id_field,value_field,source_id,expected):
        if len(raw)>MAX_JSON:
            fail("CSV byte cap exceeded")
        with self.lock:
            atlas,rev=self.snapshot()
            if rev!=expected:
                raise RevisionConflict("stale revision")
            doc=atlas.project.model_dump(mode="json")
            scene=next((x for x in doc["scenes"] if x["id"]==scene_id),None)
            layer=next((x for x in scene["layers"] if x["id"]==layer_id),None) if scene else None
            if layer is None or layer["type"]!="choropleth":
                fail("CSV target must be an existing choropleth layer")
            stream=io.StringIO(raw.decode("utf-8-sig"),newline="")
            reader=csv.DictReader(stream)
            fields=reader.fieldnames or []
            if id_field not in fields or value_field not in fields or len(fields)!=len(set(fields)):
                fail("CSV columns missing or duplicate")
            result=[]
            seen=set()
            for row in reader:
                if len(result)>=100000 or None in row:
                    fail("CSV row cap or malformed row")
                fid=row.get(id_field)
                if not fid or fid in seen:
                    fail("CSV feature id missing or duplicate")
                seen.add(fid)
                text=row.get(value_field)
                if text is None:
                    fail("CSV field missing")
                try:
                    value=None if not text.strip() else float(text)
                except ValueError as exc:
                    raise AtlasError(f"CSV invalid numeric value: {fid}") from exc
                if value is not None and not math.isfinite(value):
                    fail("CSV nonfinite value")
                result.append({"feature_id":fid,"value":value})
            layer["values"]=result
            layer["source_ids"]=sorted(set(layer["source_ids"]+[source_id]))
            return self.save(doc,expected)


def package_workspace(root,out):
    workspace=Workspace(root)
    atlas,_=workspace.snapshot()
    output=Path(out).resolve()
    if output.exists():
        fail("package output exists")
    files={d.path:d.sha256 for d in atlas.project.datasets}
    if atlas.project.narration:
        files[atlas.project.narration]=file_sha(local_path(atlas.root,atlas.project.narration))
    if (atlas.root/"README.md").is_file():
        files["README.md"]=file_sha(local_path(atlas.root,"README.md"))
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix=".atlas-package-",dir=output.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            def info(name):
                i=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
                i.compress_type=zipfile.ZIP_DEFLATED
                return i
            z.writestr(info("project.json"),canonical(atlas.project))
            for name,digest in sorted(files.items()):
                path=local_path(atlas.root,name)
                if path.stat().st_size>MAX_DATA:
                    fail("package input exceeds byte cap")
                h=hashlib.sha256()
                count=0
                with path.open("rb") as src,z.open(info(name),"w") as dest:
                    for data in iter(lambda:src.read(1024*1024),b""):
                        count+=len(data)
                        if count>MAX_DATA:
                            fail("package input grew beyond byte cap")
                        h.update(data)
                        dest.write(data)
                if h.hexdigest()!=digest:
                    fail("workspace data changed while packaging")
        os.link(temp,output)
    finally:
        Path(temp).unlink(missing_ok=True)
    return output
