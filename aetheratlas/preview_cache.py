"""Bounded in-process preview cache; only immutable encoded results are retained.

The caller supplies a validated, immutable Atlas snapshot. Project hash covers
camera, sources, chronology, viewport and style; dataset and asset hashes are
explicit inputs as well. Bundled assets must still match the running snapshot.
No disk cache or cross-process reuse is implied.
"""
from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock

from .project import canonical, check_assets, fail, sha
from .render import render_frame

CACHE_VERSION = 1


@dataclass(frozen=True)
class Preview:
    png: bytes
    metadata: bytes

    @property
    def size(self):
        return len(self.png) + len(self.metadata)


class PreviewCache:
    def __init__(self, *, max_bytes=32 * 1024 * 1024, max_entries=16):
        if type(max_bytes) is not int or type(max_entries) is not int or min(max_bytes,max_entries)<1:
            fail("preview cache limits must be positive integers")
        self.max_bytes=max_bytes
        self.max_entries=max_entries
        self._lock=RLock()
        self._entries=OrderedDict()
        self._bytes=0
        self._hits=0
        self._misses=0
        self._evictions=0

    @staticmethod
    def key(atlas,frame,profile):
        # Fonts and other shipped assets are pinned. A running process must
        # restart if its asset inventory changes, even if a new manifest is valid.
        if check_assets()!=atlas.asset_hashes:
            fail("runtime assets changed; restart studio")
        if type(frame) is not int or not 0<=frame<atlas.project.settings.frames:
            fail("frame outside project")
        return sha(canonical({"version":CACHE_VERSION,"project":atlas.project_hash,
            "data":{d.id:d.sha256 for d in atlas.project.datasets},
            "assets":atlas.asset_hashes,"frame":frame,"profile":profile,
            "transparent":False,"lod_pixels":0}))

    def _lookup(self,key):
        value=self._entries.get(key)
        if value is not None:
            self._entries.move_to_end(key)
            self._hits+=1
        else:
            self._misses+=1
        return value

    def get(self,atlas,frame,profile="draft",*,checkpoint=lambda:None):
        checkpoint()
        key=self.key(atlas,frame,profile)
        # One render at a time per studio. A concurrent same-key request will
        # observe the published entry, not allocate a duplicate frame buffer.
        with self._lock:
            checkpoint()
            value=self._lookup(key)
            if value is not None:
                return value
            compiled=atlas.compile(frame,profile)
            checkpoint()  # A superseded compile need not encode its raster.
            value=Preview(render_frame(compiled.display),canonical(compiled.metadata))
            checkpoint()  # Never publish a superseded result as current.
            if value.size<=self.max_bytes:
                while self._entries and (len(self._entries)>=self.max_entries or self._bytes+value.size>self.max_bytes):
                    _,old=self._entries.popitem(last=False)
                    self._bytes-=old.size
                    self._evictions+=1
                self._entries[key]=value
                self._bytes+=value.size
            return value

    def inspect(self,atlas,frame,profile="draft"):
        key=self.key(atlas,frame,profile)
        with self._lock:
            value=self._lookup(key)
            if value is not None:
                return value.metadata
            # Standalone inspector avoids doing an unnecessary raster encode.
            return canonical(atlas.compile(frame,profile).metadata)

    def stats(self):
        with self._lock:
            return {"entries":len(self._entries),"bytes":self._bytes,
                "hits":self._hits,"misses":self._misses,"evictions":self._evictions,
                "max_bytes":self.max_bytes,"max_entries":self.max_entries}

    def clear(self):
        with self._lock:
            self._entries.clear()
            self._bytes=0
