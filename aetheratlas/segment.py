"""Portable segment consumer contract; independent of the scene compiler."""
from pathlib import Path
from fractions import Fraction
from typing import Any, Literal
from pydantic import Field,model_validator
from .project import StrictModel,Source,local_path,file_sha,read_json,fail

class Rational(StrictModel):
    numerator: int=Field(gt=0)
    denominator: int=Field(gt=0)

class Audio(StrictModel):
    channels: int=Field(gt=0,le=32)
    sample_rate: int=Field(gt=0)

class Segment(StrictModel):
    schema_version: Literal[1]
    segment_id: str
    mp4: str
    mp4_sha256: str
    width: int=Field(gt=0)
    height: int=Field(gt=0)
    fps: Rational
    frames: int=Field(gt=0)
    duration: Rational
    pixel_format: Literal["yuv420p"]
    color_space: Literal["bt709"]
    alpha: Literal[False]
    audio: Audio | None
    captions: str
    captions_sha256: str
    poster: str
    poster_sha256: str
    source_ids: list[str]
    sources: list[Source]
    fingerprint: str
    parameters: dict[str,Any]
    geometry_repairs: list[dict[str,Any]]
    commands: list[list[str]]
    elapsed_seconds: float=Field(ge=0,allow_inf_nan=False)

    @model_validator(mode="after")
    def check_contract(self):
        fps=Fraction(self.fps.numerator,self.fps.denominator)
        duration=Fraction(self.duration.numerator,self.duration.denominator)
        if duration!=self.frames/fps or self.width%2 or self.height%2:
            fail("segment duration/dimensions violate frame contract")
        if set(self.source_ids)!={s.id for s in self.sources}:
            fail("segment source inventory mismatch")
        if len(set((self.mp4,self.poster,self.captions)))!=3:
            fail("segment paths must be distinct")
        return self

def read_segment(path: str | Path,*,verify_media: bool=True) -> Segment:
    path=Path(path).resolve()
    segment=Segment.model_validate(read_json(path))
    for relative,digest in ((segment.mp4,segment.mp4_sha256),(segment.poster,segment.poster_sha256),(segment.captions,segment.captions_sha256)):
        if file_sha(local_path(path.parent,relative))!=digest:
            fail(f"segment companion hash mismatch: {relative}")
    if verify_media:
        from .video import checked_video
        checked_video(local_path(path.parent,segment.mp4),segment.width,segment.height,
                      Fraction(segment.fps.numerator,segment.fps.denominator),segment.frames)
    return segment
