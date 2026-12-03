"""Latest-request scheduler for the single local interactive studio.

At most one active operation and one queued operation. Superseded callers
are released immediately; native GEOS/Skia calls cannot be interrupted safely,
so the worker checks cancellation at compile/encode/publication boundaries.
"""
from concurrent.futures import Future
from dataclasses import dataclass,field
from threading import Condition,Event,Thread


class PreviewSuperseded(Exception):
    pass


@dataclass(eq=False)
class Work:
    atlas: object
    frame: int
    profile: str
    future: Future=field(default_factory=Future)
    cancelled: Event=field(default_factory=Event)

    def checkpoint(self):
        if self.cancelled.is_set():
            raise PreviewSuperseded("preview superseded or cancelled")


class LatestPreview:
    def __init__(self,cache):
        self.cache=cache
        self._cv=Condition()
        self._active=None
        self._pending=None
        self._worker=None
        self._closed=False

    @staticmethod
    def _cancel(work):
        if work is not None:
            work.cancelled.set()
            if not work.future.done():
                work.future.set_exception(PreviewSuperseded("preview superseded or cancelled"))

    def submit(self,atlas,frame,profile="draft"):
        work=Work(atlas,frame,profile)
        with self._cv:
            if self._closed:
                raise PreviewSuperseded("preview scheduler is closed")
            self._cancel(self._pending)
            self._cancel(self._active)
            self._pending=work
            if self._worker is None:
                self._worker=Thread(target=self._run,name="atlas-preview",daemon=True)
                self._worker.start()
            self._cv.notify()
        return work

    def cancel(self,work):
        with self._cv:
            if self._pending is work:
                self._pending=None
            self._cancel(work)
            self._cv.notify_all()

    def _run(self):
        while True:
            with self._cv:
                self._cv.wait_for(lambda:self._closed or self._pending is not None)
                if self._closed:
                    return
                work=self._pending
                self._pending=None
                self._active=work
            try:
                work.checkpoint()
                result=self.cache.get(work.atlas,work.frame,work.profile,checkpoint=work.checkpoint)
                work.checkpoint()
            except Exception as exc:
                with self._cv:
                    if not work.future.done():
                        work.future.set_exception(exc)
            else:
                with self._cv:
                    if not work.future.done():
                        work.future.set_result(result)
            finally:
                with self._cv:
                    self._active=None
                    self._cv.notify_all()

    def close(self):
        with self._cv:
            self._closed=True
            self._cancel(self._pending)
            self._pending=None
            self._cancel(self._active)
            worker=self._worker
            self._cv.notify_all()
        if worker is not None:
            worker.join()
