"""Immutable display list, vector glyphs, native CPU Skia rasterization.

No map facts or temporal inference live in the raster backend.
"""
from __future__ import annotations

import math
import os
from contextlib import contextmanager
from contextvars import ContextVar
import random
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from html import escape

from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen

from .project import ASSETS, fail


@dataclass(frozen=True)
class Theme:
    paper: str
    sea: str
    land: str
    coast: str
    ink: str
    muted: str
    accent: str
    grid: str
    font: str
    texture: str
    plate: str
    palette: tuple[str,...]


THEMES = {
    # Palette adapted from DocuFrame MIT vintage-atlas; see notices.
    "vintage-atlas": Theme("#E9DCC0","#D8C8A6","#F4EAD2","#8A7354","#3B2A1A","#6D583C","#9C2F1F","#B8A381","serif","grain","double",("#F2D8AF","#DDB684","#BF8B59","#A2593C","#79372C")),
    "cinematic-dark": Theme("#101A27","#182C3E","#354A56","#77919A","#F4E7CB","#B4C4CC","#E9B765","#314959","sans","vignette","minimal",("#384F67","#526D82","#748E9A","#B5A180","#E9B765")),
    "editorial-dossier": Theme("#F1EADB","#CBD6D6","#F9F4E7","#7D8B88","#272C2A","#535D56","#A13030","#A8B9B7","sans","paper","card",("#E5D8B6","#D1B68C","#AC9270","#8C6D61","#984E43")),
    "modern-analytical": Theme("#F8FAFC","#DDECF4","#F5F7F9","#7D91A3","#172A3B","#4B5D6A","#0B688A","#C0D4DF","sans","none","rule",("#E2F0F6","#ACD4E5","#70B1CC","#3589AE","#075C82")),
    "ink-engraved": Theme("#EEE6D1","#E1D8C3","#F8F1DF","#68614E","#2B2A25","#625B4E","#A43D31","#B9AF98","serif","engrave","double",("#ECE6D4","#D8CEB8","#B6AC95","#8B806C","#594F40")),
}


def num(value):
    if not math.isfinite(value):
        fail("nonfinite screen coordinate")
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def attrs(values):
    return " ".join(f'{key}="{escape(str(value),quote=True)}"' for key,value in values.items())


def element(tag,**kw):
    return f"<{tag} {attrs({k.replace('_','-'):v for k,v in kw.items()})}/>"


def rect(x,y,w,h,fill,stroke="none",sw=0,**more):
    return element("rect",x=num(x),y=num(y),width=num(w),height=num(h),fill=fill,stroke=stroke,stroke_width=num(sw),**more)


def circle(x,y,r,fill,stroke="none",sw=0,**more):
    return element("circle",cx=num(x),cy=num(y),r=num(r),fill=fill,stroke=stroke,stroke_width=num(sw),**more)


def path(d,fill="none",stroke="none",sw=0,**more):
    return element("path",d=d,fill=fill,stroke=stroke,stroke_width=num(sw),fill_rule="evenodd",
                   stroke_linejoin="round",stroke_linecap="round",**more)


def line(x1,y1,x2,y2,stroke,sw=1,**more):
    return path(f"M{num(x1)} {num(y1)}L{num(x2)} {num(y2)}",stroke=stroke,sw=sw,**more)


# Experimental optional path; retain the exact reference by default until
# cross-platform evidence supports promotion. Generic sequences keep reference semantics.
_PATH_BACKENDS=("reference","array")
_PATH_BACKEND=ContextVar("atlas_path_backend",default=os.environ.get("ATLAS_PATH_BACKEND","reference"))


@contextmanager
def path_backend(name):
    if name not in _PATH_BACKENDS:
        fail("unknown SVG path backend")
    token=_PATH_BACKEND.set(name)
    try:
        yield
    finally:
        _PATH_BACKEND.reset(token)


def coords_path_reference(coords,closed=False):
    return "M"+"L".join(f"{num(x)} {num(y)}" for x,y in coords)+("Z" if closed else "")


def coords_path_array(coords,closed=False):
    # Shapely's per-coordinate iterator allocates a tuple for each row.
    # Bulk extraction and compiled finite checking remove that overhead.
    from shapely.coords import CoordinateSequence
    if not isinstance(coords,CoordinateSequence) or len(coords)<64:
        return coords_path_reference(coords,closed)
    import numpy as np
    a=np.asarray(coords)
    if a.ndim!=2 or a.shape[1]!=2:
        return coords_path_reference(coords,closed)
    if not np.isfinite(a).all():
        fail("nonfinite screen coordinate")
    # Keep CPython's exact formatting, including signed zero and ties.
    return "M"+"L".join(f"{x:.4f}".rstrip("0").rstrip(".")+" "+f"{y:.4f}".rstrip("0").rstrip(".")
                         for x,y in a.tolist())+("Z" if closed else "")


def coords_path(coords,closed=False):
    backend=_PATH_BACKEND.get()
    if backend=="reference":
        return coords_path_reference(coords,closed)
    if backend=="array":
        return coords_path_array(coords,closed)
    fail("unknown SVG path backend")


def geometry_path(g):
    if g.geom_type=="Polygon":
        return coords_path(g.exterior.coords,True)+"".join(coords_path(h.coords,True) for h in g.interiors)
    if g.geom_type=="LineString":
        return coords_path(g.coords)
    if hasattr(g,"geoms"):
        return "".join(geometry_path(p) for p in g.geoms if not p.is_empty and p.geom_type!="Point")
    return ""


@lru_cache(maxsize=2)
def font(kind):
    f=TTFont(ASSETS/("NotoSerif-Regular.ttf" if kind=="serif" else "NotoSans-Regular.ttf"))
    return f.getGlyphSet(),f.getBestCmap(),f["head"].unitsPerEm,f["hmtx"].metrics


@lru_cache(maxsize=2048)
def glyph_for(char,kind):
    for name in (kind,"serif" if kind=="sans" else "sans"):
        glyphs,cmap,upem,metrics=font(name)
        if ord(char) in cmap:
            return glyphs,cmap[ord(char)],upem,metrics
    glyphs,cmap,upem,metrics=font(kind)
    return glyphs,cmap.get(0xFFFD,".notdef"),upem,metrics


def font_supported(text,kind="sans"):
    return all(ord(c) in font(kind)[1] or ord(c) in font("serif" if kind=="sans" else "sans")[1]
               for c in unicodedata.normalize("NFC",text))


@lru_cache(maxsize=8192)
def text_width(text,size,kind="sans"):
    total=0.
    for char in unicodedata.normalize("NFC",text):
        _,glyph,upem,metrics=glyph_for(char,kind)
        total+=metrics[glyph][0]*size/upem
    return total


@lru_cache(maxsize=4096)
def text_outline(text,size,kind):
    commands=[]
    x=0.
    for char in unicodedata.normalize("NFC",text):
        glyphs,glyph,upem,metrics=glyph_for(char,kind)
        scale=size/upem
        pen=SVGPathPen(glyphs,ntos=num)
        glyphs[glyph].draw(TransformPen(pen,(scale,0,0,-scale,x,0)))
        commands.append(pen.getCommands())
        x+=metrics[glyph][0]*scale
    return "".join(commands)


def text(x,y,value,size,color,kind="sans",anchor="start"):
    # GeoJSON properties may bypass the project schema; replace invalid XML controls.
    value="".join(c if ord(c) in (9,10,13) or 32<=ord(c)<=0xD7FF or 0xE000<=ord(c)<=0xFFFD or 0x10000<=ord(c)<=0x10FFFF else "\uFFFD" for c in value)
    if not value:
        return ""
    width=text_width(value,size,kind)
    if anchor=="middle":
        x-=width/2
    elif anchor=="end":
        x-=width
    d=text_outline(value,size,kind)
    return f'<g transform="translate({num(x)} {num(y)})" role="img" aria-label="{escape(value,quote=True)}"><title>{escape(value)}</title>{path(d,fill=color)}</g>'


def fit_text(value,size,max_width,kind="sans",minimum=10):
    while size>minimum and text_width(value,size,kind)>max_width:
        size=max(minimum,size*.9)
    if text_width(value,size,kind)>max_width:
        while value and text_width(value+"…",size,kind)>max_width:
            value=value[:-1]
        value+="…"
    return value,size


def texture(theme,width,height,seed):
    """Fixed deterministic vector-only texture; never changes with frame index."""
    if theme.texture=="none":
        return ()
    rng=random.Random(seed)
    if theme.texture=="vignette":
        # Discrete edge darkening; no scene-coordinate or geometry change.
        return tuple(rect(i*width*.008,i*height*.008,width*(1-i*.016),height*(1-i*.016),
                          "none","#050A11",max(1,width*.008),opacity=".09") for i in range(9))
    if theme.texture=="engrave":
        return tuple(line(width*.018,y,width*.035,y,theme.muted,max(.4,width/2000),opacity=".22")
                     for y in range(8,height,7))+tuple(line(width*.965,y,width*.982,y,theme.muted,max(.4,width/2000),opacity=".22")
                     for y in range(8,height,7))
    return tuple(circle(rng.uniform(0,width),rng.uniform(0,height),rng.uniform(.3,1.3)*min(width,height)/540,
                        theme.muted,opacity=".12" if theme.texture=="grain" else ".065") for _ in range(850))


@dataclass(frozen=True)
class DisplayList:
    width: int
    height: int
    title: str
    definitions: tuple[str,...]
    elements: tuple[str,...]

    def svg(self):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}" role="img"><title>{escape(self.title)}</title><defs>'
                +"".join(self.definitions)+"</defs>"+"".join(self.elements)+"</svg>").encode("utf-8")


def render_frame(display,format="png"):
    if format=="svg":
        return display.svg()
    if format!="png":
        fail("format must be png or svg")
    # Cinematic display lists explicitly composite their embedded raster planes.
    # The original vector-only display path is unchanged.
    if hasattr(display,"rasterize"):
        return display.rasterize()
    import skia
    surface=skia.Surface(display.width,display.height)
    # Keep the SVG buffer alive for the entire DOM parse/render lifetime.
    svg=display.svg()
    stream=skia.MemoryStream(svg)
    dom=skia.SVGDOM.MakeFromStream(stream)
    if dom is None:
        fail("Skia rejected generated SVG display list")
    dom.setContainerSize(skia.Size(display.width,display.height))
    surface.getCanvas().clear(skia.ColorTRANSPARENT)
    dom.render(surface.getCanvas())
    data=surface.makeImageSnapshot().encodeToData(skia.kPNG,100)
    if data is None:
        fail("Skia PNG encoding failed")
    return bytes(data)
