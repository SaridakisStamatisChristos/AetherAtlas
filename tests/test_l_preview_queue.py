from threading import Event
import pytest

from aetheratlas.preview_queue import LatestPreview,PreviewSuperseded
from aetheratlas.preview_cache import PreviewCache
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas


class ControlledCache:
    def __init__(self):
        self.entered=Event()
        self.release=Event()
        self.calls=[]
    def get(self,atlas,frame,profile,*,checkpoint):
        self.calls.append(frame)
        if frame==1:
            self.entered.set()
            if not self.release.wait(5):
                raise RuntimeError("test release timeout")
        checkpoint()
        if frame==9:
            raise ValueError("injected render failure")
        return frame


def test_latest_pending_only_and_recovery():
    cache=ControlledCache()
    q=LatestPreview(cache)
    try:
        active=q.submit(None,1)
        assert cache.entered.wait(5)
        pending=q.submit(None,2)
        last=q.submit(None,3)
        for work in (active,pending):
            with pytest.raises(PreviewSuperseded):
                work.future.result(timeout=1)
        cache.release.set()
        assert last.future.result(timeout=5)==3
        assert cache.calls==[1,3]
        with pytest.raises(ValueError,match="injected"):
            q.submit(None,9).future.result(timeout=5)
        assert q.submit(None,4).future.result(timeout=5)==4
    finally:
        cache.release.set()
        q.close()
    with pytest.raises(PreviewSuperseded):
        q.submit(None,5)


def test_cancel_pending_and_active():
    cache=ControlledCache()
    q=LatestPreview(cache)
    try:
        active=q.submit(None,1)
        assert cache.entered.wait(5)
        pending=q.submit(None,2)
        q.cancel(pending)
        with pytest.raises(PreviewSuperseded):
            pending.future.result(timeout=1)
        cache.release.set()
        assert q.submit(None,4).future.result(timeout=5)==4
        assert cache.calls==[1,4]
    finally:
        cache.release.set()
        q.close()


def test_superseded_compile_skips_encode(tmp_path,monkeypatch):
    atlas=Atlas(create_example(tmp_path/"map",seconds=1))
    cache=PreviewCache()
    entered=Event()
    release=Event()
    compile_original=atlas.compile
    import aetheratlas.preview_cache as module
    encode_original=module.render_frame
    encodes=[]
    def compile_block(frame,profile):
        if frame==0:
            entered.set()
            if not release.wait(5):
                raise RuntimeError("test release timeout")
        return compile_original(frame,profile)
    def encode(display):
        encodes.append(display)
        return encode_original(display)
    monkeypatch.setattr(atlas,"compile",compile_block)
    monkeypatch.setattr(module,"render_frame",encode)
    q=LatestPreview(cache)
    try:
        old=q.submit(atlas,0)
        assert entered.wait(5)
        new=q.submit(atlas,1)
        with pytest.raises(PreviewSuperseded):
            old.future.result(timeout=1)
        release.set()
        entry=new.future.result(timeout=5)
        assert len(encodes)==1
        assert entry.png==encode_original(compile_original(1,"draft").display)
        assert cache.stats()["entries"]==1
    finally:
        release.set()
        q.close()
