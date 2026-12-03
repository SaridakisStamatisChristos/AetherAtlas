"""Typed Python facade for the same core used by CLI and studio."""
from pathlib import Path
from typing import Any, Literal
from .geo import ellipsoidal_area as _area
from .project import Project, load_project as _load
from .scene import Atlas, CompiledScene
from .render import render_frame as _render
from .video import render_video as _video, Cancellation

Profile=Literal["native","low","draft","hd"]
Format=Literal["png","svg"]

def load_project(path: str | Path) -> Project:
    return _load(path)[1]

def validate(path: str | Path) -> dict[str, Any]:
    atlas=Atlas(path)
    return {"project_sha256":atlas.project_hash,"geometry_repairs":atlas.repairs,"frames":atlas.project.settings.frames}

def compile_scene(path: str | Path,frame: int,profile: Profile="native") -> CompiledScene:
    return Atlas(path).compile(frame,profile)

def render_frame(scene: CompiledScene,format: Format="png") -> bytes:
    return _render(scene.display,format)

def render_video(path: str | Path,profile: Profile="draft",*,resume: bool=False,overwrite: bool=False,cancel: Cancellation | None=None) -> tuple[Path,dict[str, Any]]:
    return _video(path,profile,resume=resume,overwrite=overwrite,cancel=cancel)


def ellipsoidal_area(geojson_geometry: dict[str, Any]) -> float:
    """WGS84 geodesic area in square metres; reject ambiguous large polygons."""
    return _area(geojson_geometry)
