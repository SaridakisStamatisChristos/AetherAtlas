"""Canonical validated project boundary; no executable input or network access."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_JSON = 10 * 1024 * 1024
MAX_DATA = 256 * 1024 * 1024
MAX_VERTICES = 2_000_000
MAX_FEATURES = 100_000
ASSETS = Path(__file__).parent / "assets"
THEMES = ("vintage-atlas", "cinematic-dark", "editorial-dossier", "modern-analytical", "ink-engraved")
Slug = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,95}$")]
Number = Annotated[float, Field(allow_inf_nan=False)]
Status = Literal["documented", "approximate", "disputed", "illustrative", "unknown"]


class AtlasError(ValueError):
    """Invalid or unsupported input, with an actionable diagnostic."""


def fail(message: str) -> None:
    raise AtlasError(message)


def unique_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            fail(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path: Path, limit: int = MAX_JSON):
    if path.stat().st_size > limit:
        fail(f"{path.name}: byte limit exceeded")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs,
                          parse_constant=lambda value: fail(f"nonfinite JSON value: {value}"))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise AtlasError(f"{path.name}: {exc}") from exc


def canonical(obj) -> bytes:
    if isinstance(obj, BaseModel):
        obj = obj.model_dump(mode="json")
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git_blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def check_assets() -> dict[str, str]:
    result = {}
    for record in read_json(ASSETS / "manifest.json"):
        path = ASSETS / record["destination"]
        data = path.read_bytes()
        if git_blob(data) != record["git_blob"]:
            fail(f"bundled asset changed: {path.name}")
        result[path.name] = sha(data)
    return result


def local_path(root: Path, relative: str, *, exists: bool = True) -> Path:
    if not relative or "\\" in relative or ":" in relative or "\x00" in relative:
        fail(f"unsafe relative path: {relative!r}")
    parts = relative.split("/")
    if any(p in ("", ".", "..") for p in parts):
        fail(f"unsafe relative path: {relative!r}")
    # Use the same portable file-name grammar on both supported platforms.
    reserved={"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}
    if any(part.endswith((" ",".")) or re.search(r'[<>:"|?*\x00-\x1f]',part)
           or part.split(".",1)[0].upper() in reserved for part in parts):
        fail(f"unsafe nonportable path: {relative!r}")
    root = root.resolve()
    target = root.joinpath(*parts)
    if not target.resolve().is_relative_to(root):
        fail(f"path escapes workspace: {relative!r}")
    if exists and not target.is_file():
        fail(f"missing workspace file: {relative}")
    return target


def atomic_write(path: Path, data: bytes, *, overwrite: bool = True):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".atlas-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            os.replace(name, path)
        else:
            # Atomic create without replacing an existing target.
            os.link(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    @model_validator(mode="before")
    @classmethod
    def xml_safe_strings(cls,value):
        # XML 1.0 disallows control characters and lone surrogate code points.
        # Validate all strings at the canonical boundary, not just at SVG export.
        def visit(item):
            if isinstance(item,str):
                if any(not (ord(c) in (9,10,13) or 32<=ord(c)<=0xD7FF or 0xE000<=ord(c)<=0xFFFD or 0x10000<=ord(c)<=0x10FFFF) for c in item):
                    fail("text contains invalid XML/Unicode characters")
            elif isinstance(item,list):
                for child in item:
                    visit(child)
            elif isinstance(item,dict):
                for key,child in item.items():
                    visit(key)
                    visit(child)
        visit(value)
        return value


class Source(StrictModel):
    id: Slug
    title: Annotated[str, Field(min_length=1, max_length=500)]
    rights: Annotated[str, Field(min_length=1, max_length=200)]
    locator: Annotated[str, Field(min_length=1, max_length=1000)]
    author: str = ""
    published: str = ""
    accessed: str = ""
    page: str = ""
    notes: str = ""


class Dataset(StrictModel):
    id: Slug
    path: str
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    source_ids: list[Slug] = Field(min_length=1)
    role: Literal["modern-basemap", "historical", "illustrative", "thematic"]


class Settings(StrictModel):
    width: int = Field(default=1920, ge=320, le=3840)
    height: int = Field(default=1080, ge=240, le=3840)
    fps: Literal[24, 25, 30] = 30
    frames: int = Field(ge=1, le=54000)
    theme: Literal["vintage-atlas", "cinematic-dark", "editorial-dossier", "modern-analytical", "ink-engraved"] = "vintage-atlas"
    seed: int = Field(default=42, ge=0, le=2**32-1)

    @model_validator(mode="after")
    def limits(self):
        if self.width * self.height > 3840 * 2160 or self.frames > self.fps * 1800:
            fail("profile exceeds pixel or 30-minute cap")
        return self


def position(p: list[float]):
    if len(p) != 2 or not all(math.isfinite(x) for x in p) or not -180 <= p[0] <= 180 or not -90 <= p[1] <= 90:
        fail(f"invalid CRS84 position: {p!r}")
    return p


class MapSpec(StrictModel):
    projection: Literal["equirectangular", "mercator", "equal-earth", "albers", "lambert-conformal", "robinson", "orthographic"] = "equirectangular"
    extent: list[Number] = Field(min_length=4, max_length=4)
    central_meridian: Number = Field(default=0, ge=-180, le=180)
    projection_parameters: dict[str, Number] = Field(default_factory=dict, max_length=3)

    @model_validator(mode="after")
    def bounds(self):
        w, s, e, n = self.extent
        m = self.central_meridian
        if not (m-180 <= w < e <= m+180 and -90 <= s < n <= 90):
            fail("extent must be ordered within the selected meridian and latitude domain")
        if self.projection == "mercator" and (s < -85.05112878 or n > 85.05112878):
            fail("Mercator extent exceeds cutoff")
        from .geo import projection_key, transformers, domain
        key=projection_key(self)
        limit,cutoff=domain(key)
        if self.projection in ("albers","lambert-conformal") and (s < -cutoff or n > cutoff):
            fail("regional extent exceeds supported non-polar domain")
        if e<=m-limit or w>=m+limit:
            fail("extent outside visible hemisphere")
        transformers(key)
        return self


class Version(StrictModel):
    entity_id: Slug
    version_id: Slug
    dataset: Slug
    feature_id: Slug
    valid_from: int
    valid_to: int | None = None
    status: Status
    source_ids: list[Slug] = Field(min_length=1)
    confidence: Literal["low", "medium", "high", "unspecified"] = "unspecified"
    notes: str = ""
    claim_group: Slug | None = None

    @model_validator(mode="after")
    def interval(self):
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            fail("historical interval must be nonempty and half-open")
        return self


class PointSpec(StrictModel):
    id: Slug
    coordinates: list[Number] = Field(min_length=2, max_length=2)
    label: str = Field(default="", max_length=160)
    value: Number | None = None
    priority: int = 0

    @model_validator(mode="after")
    def coords(self):
        position(self.coordinates)
        return self


class ValueRecord(StrictModel):
    feature_id: Slug
    value: Number | None
    valid_from: int = -100000
    valid_to: int | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            fail("value interval must be nonempty")
        return self


def no_overlap(records, key):
    groups = {}
    for record in records:
        groups.setdefault(key(record), []).append(record)
    for group in groups.values():
        group.sort(key=lambda item: item.valid_from)
        for previous, current in zip(group, group[1:]):
            if previous.valid_to is None or current.valid_from < previous.valid_to:
                fail("overlapping validity intervals")


class Layer(StrictModel):
    id: Slug
    type: Literal["geometry", "territory", "claim", "route", "points", "choropleth", "symbols"]
    visible: bool = True
    locked: bool = False
    dataset: Slug | None = None
    role: Literal["modern-basemap", "historical", "illustrative", "thematic"] | None = None
    label: str = Field(default="", max_length=160)
    status: Status = "illustrative"
    source_ids: list[Slug] = Field(default_factory=list)
    points: list[PointSpec] = Field(default_factory=list, max_length=10000)
    route: list[list[Number]] = Field(default_factory=list, max_length=10000)
    mode: Literal["geodesic", "polyline", "schematic"] = "geodesic"
    progress: Number = Field(default=1, ge=0, le=1)
    versions: list[Version] = Field(default_factory=list, max_length=100000)
    values: list[ValueRecord] = Field(default_factory=list, max_length=100000)
    unit: str = Field(default="", max_length=80)
    bins: list[Number] = Field(default_factory=list, max_length=10)
    classification: Literal["manual", "equal"] = "manual"
    classes: int = Field(default=5, ge=2, le=9)
    max_value: Number | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def semantics(self):
        if self.type in ("geometry", "choropleth") and self.dataset is None:
            fail("geometry and choropleth layers need a dataset")
        if self.type in ("territory", "claim"):
            if not self.versions:
                fail("historical layer needs feature versions")
            if self.type == "territory":
                no_overlap(self.versions, lambda v: v.entity_id)
            else:
                no_overlap(self.versions, lambda v: (v.entity_id, v.claim_group))
            if len({v.version_id for v in self.versions}) != len(self.versions):
                fail("duplicate historical version id")
        elif self.type != "geometry" and not self.source_ids:
            fail("layer needs explicit source attribution")
        if self.type == "route":
            if len(self.route) < 2:
                fail("route needs at least two waypoints")
            for p in self.route:
                position(p)
        if len({p.id for p in self.points}) != len(self.points):
            fail("duplicate point id")
        if self.type == "choropleth":
            if not self.unit:
                fail("choropleth requires units")
            if self.classification == "manual" and (len(self.bins) < 2 or any(a >= b for a,b in zip(self.bins,self.bins[1:]))):
                fail("manual bins must increase strictly")
            no_overlap(self.values, lambda v: v.feature_id)
            if self.classification=="manual" and any(v.value is not None and not self.bins[0]<=v.value<=self.bins[-1] for v in self.values):
                fail("choropleth value outside fixed manual bins")
        if self.type == "symbols":
            if not self.unit or self.max_value is None:
                fail("symbols require units and a fixed positive maximum")
            if any(p.value is not None and not 0 <= p.value <= self.max_value for p in self.points):
                fail("symbol value outside fixed nonnegative range")
        return self


class Key(StrictModel):
    frame: int = Field(ge=0)
    value: Number
    easing: Literal["linear", "smoothstep", "cubic", "step"] = "linear"


class Track(StrictModel):
    target: str
    keys: list[Key] = Field(min_length=1, max_length=10000)

    @model_validator(mode="after")
    def ordered(self):
        if any(a.frame >= b.frame for a,b in zip(self.keys,self.keys[1:])):
            fail("keyframes must be sorted and unique")
        return self


class Overlay(StrictModel):
    id: Slug
    type: Literal["title", "caption", "source-card"]
    text: str = Field(min_length=1, max_length=350)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    source_ids: list[Slug] = Field(default_factory=list)
    animation_origin_frame: int | None = Field(default=None,ge=0)

    @model_validator(mode="after")
    def animation_origin(self):
        if self.animation_origin_frame is not None and (self.type!="source-card" or self.animation_origin_frame>self.start_frame):
            fail("source-card animation origin must precede or equal overlay start")
        return self


class Event(StrictModel):
    id: Slug
    year: int
    title: str = Field(min_length=1,max_length=160)
    status: Status
    source_ids: list[Slug] = Field(min_length=1)
    coordinates: list[Number] | None = None
    notes: str = Field(default="",max_length=1000)

    @model_validator(mode="after")
    def location(self):
        if self.coordinates is not None:
            position(self.coordinates)
        return self


class Scene(StrictModel):
    id: Slug
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    map: MapSpec
    year: int = 1
    events: list[Event] = Field(default_factory=list,max_length=1000)
    snapshot_fade_frames: int = Field(default=0,ge=0,le=300)
    layers: list[Layer] = Field(max_length=1000)
    tracks: list[Track] = Field(default_factory=list, max_length=1000)
    overlays: list[Overlay] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def timeline(self):
        if self.start_frame >= self.end_frame:
            fail("empty scene")
        ids = {x.id for x in self.layers}
        if len(ids) != len(self.layers) or len({o.id for o in self.overlays}) != len(self.overlays):
            fail("duplicate layer or overlay id")
        if len({t.target for t in self.tracks}) != len(self.tracks):
            fail("duplicate track target")
        if len({e.id for e in self.events})!=len(self.events):
            fail("duplicate event id")
        year_track=next((t for t in self.tracks if t.target=="history.year"),None)
        if self.snapshot_fade_frames:
            if year_track is None or not any(l.type in ("territory","claim") for l in self.layers):
                fail("snapshot fade requires a discrete history track and historical geometry")
            changes=[b.frame for a,b in zip(year_track.keys,year_track.keys[1:]) if a.value!=b.value]
            if any(b-a<self.snapshot_fade_frames for a,b in zip(changes,changes[1:])):
                fail("snapshot transitions overlap")
            if changes and changes[-1]+self.snapshot_fade_frames>self.end_frame:
                fail("snapshot transition exceeds scene end")
        routes = {f"{layer.id}.progress" for layer in self.layers if layer.type == "route"}
        targets = routes | {"camera.zoom", "camera.rotation", "camera.center_lon", "camera.center_lat", "history.year"}
        for track in self.tracks:
            if track.target not in targets:
                fail(f"unknown or unsupported track target: {track.target}")
            for key in track.keys:
                if not self.start_frame <= key.frame < self.end_frame:
                    fail("keyframe outside scene")
                if track.target in routes and not 0 <= key.value <= 1:
                    fail("route progress outside [0,1]")
                if track.target == "camera.zoom" and not 0.05 <= key.value <= 100:
                    fail("camera zoom outside [0.05,100]")
                if track.target == "camera.center_lat":
                    cutoff=85.05112878 if self.map.projection=="mercator" else 89.5 if self.map.projection in ("albers","lambert-conformal") else 90
                    if not -cutoff <= key.value <= cutoff:
                        fail("camera latitude outside projection domain")
                if track.target == "camera.center_lon" and not self.map.central_meridian-(90 if self.map.projection=="orthographic" else 180) <= key.value <= self.map.central_meridian+(90 if self.map.projection=="orthographic" else 180):
                    fail("camera longitude outside seam domain")
                if track.target == "history.year" and (not key.value.is_integer() or key.easing != "step"):
                    fail("historical year track requires integer values and step easing")
        lon=next((t for t in self.tracks if t.target=="camera.center_lon"),None)
        lat=next((t for t in self.tracks if t.target=="camera.center_lat"),None)
        if lon and any(abs(a.value-b.value)>180 and b.easing!="step" for a,b in zip(lon.keys,lon.keys[1:])):
            fail("camera track crosses its map seam; change the central meridian or use a cut")
        if lon and lat and [(k.frame,k.easing) for k in lon.keys]!=[(k.frame,k.easing) for k in lat.keys]:
            fail("paired camera center axes must share frame indices and easing")
        captions=sorted((o for o in self.overlays if o.type=="caption"),key=lambda o:o.start_frame)
        if any(a.end_frame>b.start_frame for a,b in zip(captions,captions[1:])):
            fail("caption intervals must not overlap")
        for overlay in self.overlays:
            if not self.start_frame <= overlay.start_frame < overlay.end_frame <= self.end_frame:
                fail("overlay interval outside scene")
        return self


class Project(StrictModel):
    schema_version: Literal[1] = 1
    id: Slug
    title: str = Field(min_length=1, max_length=160)
    settings: Settings
    sources: list[Source] = Field(min_length=1, max_length=10000)
    datasets: list[Dataset] = Field(default_factory=list, max_length=1000)
    scenes: list[Scene] = Field(min_length=1, max_length=1000)
    narration: str | None = None

    @model_validator(mode="after")
    def references(self):
        sources = {x.id for x in self.sources}
        datasets = {x.id: x for x in self.datasets}
        if len(sources) != len(self.sources) or len(datasets) != len(self.datasets) or len({s.id for s in self.scenes}) != len(self.scenes):
            fail("duplicate project id")
        def source_refs(refs):
            if not set(refs) <= sources:
                fail("unknown source reference")
        end = 0
        for dataset in self.datasets:
            source_refs(dataset.source_ids)
        for scene in self.scenes:
            if scene.start_frame != end:
                fail("scenes must partition film frames without gaps or overlaps")
            end = scene.end_frame
            for layer in scene.layers:
                source_refs(layer.source_ids)
                if layer.dataset is not None:
                    if layer.dataset not in datasets:
                        fail("unknown layer dataset")
                    if layer.role and layer.role != datasets[layer.dataset].role:
                        fail("layer/dataset role mismatch")
                    if datasets[layer.dataset].role=="illustrative" and layer.status not in ("illustrative","unknown"):
                        fail("illustrative dataset cannot be promoted to factual evidence")
                for version in layer.versions:
                    source_refs(version.source_ids)
                    if version.dataset not in datasets or datasets[version.dataset].role not in ("historical","illustrative"):
                        fail("historical version needs historical or explicitly illustrative dataset")
                    if datasets[version.dataset].role == "illustrative" and version.status not in ("illustrative", "unknown"):
                        fail("illustrative geometry cannot become historical evidence")
            for overlay in scene.overlays:
                source_refs(overlay.source_ids)
            for event in scene.events:
                source_refs(event.source_ids)
        if end != self.settings.frames:
            fail("scene partition does not match film length")
        return self


def load_project(path: str | Path) -> tuple[Path, Project]:
    root = Path(path).resolve()
    if root.is_file():
        if root.name != "project.json":
            fail("workspace file must be project.json")
        root = root.parent
    project = Project.model_validate(read_json(local_path(root,"project.json")))
    validate_data_files(root,project)
    return root, project


def validate_data_files(root: Path,project: Project):
    total=0
    for dataset in project.datasets:
        file=local_path(root,dataset.path)
        size=file.stat().st_size
        total+=size
        if size>MAX_DATA or total>MAX_DATA or file_sha(file)!=dataset.sha256:
            fail(f"dataset/project byte cap or checksum mismatch: {dataset.id}")
    if project.narration:
        audio=local_path(root,project.narration)
        if audio.suffix.lower() not in (".wav",".mp3"):
            fail("narration must be a local WAV or MP3 file")
        if audio.stat().st_size>MAX_DATA:
            fail("narration exceeds byte limit")
        with audio.open("rb") as stream:
            magic=stream.read(12)
        if audio.suffix.lower()==".wav" and not (magic[:4] in (b"RIFF",b"RF64") and magic[8:12]==b"WAVE"):
            fail("narration WAV header is invalid")
        if audio.suffix.lower()==".mp3" and not (magic.startswith(b"ID3") or len(magic)>1 and magic[0]==255 and magic[1]&224==224):
            fail("narration MP3 header is invalid")
