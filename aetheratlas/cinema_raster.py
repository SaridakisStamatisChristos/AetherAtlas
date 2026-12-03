"""Composite the trusted generated cinematic SVG with explicit raster planes.

Skia's SVGDOM binding does not load embedded image data. Preserve paint
order, ancestor transforms and rectangular clips while drawing decoded
PNG images directly on the same Skia CPU canvas as vector groups.
Never load arbitrary external SVG resources.
"""
from __future__ import annotations
import base64
import copy
import math
import re
import xml.etree.ElementTree as ET
from .project import fail

SVG="{http://www.w3.org/2000/svg}"
XLINK="{http://www.w3.org/1999/xlink}"
ET.register_namespace("",SVG[1:-1])
ET.register_namespace("xlink",XLINK[1:-1])

def rasterize(raw,width,height):
    import skia
    root=ET.fromstring(raw)
    if root.tag!=SVG+"svg" or width*height>3840*2160:
        fail("invalid cinematic display dimensions")
    surface=skia.Surface(width,height)
    canvas=surface.getCanvas()
    canvas.clear(skia.ColorTRANSPARENT)
    definitions=root.find(SVG+"defs")
    clips={}
    if definitions is not None:
        for clip in definitions.findall(SVG+"clipPath"):
            children=list(clip)
            if len(children)==1 and children[0].tag==SVG+"rect":
                clips[clip.attrib["id"]]=tuple(float(children[0].attrib[k]) for k in ("x","y","width","height"))
    def shallow(node):
        return ET.Element(node.tag,dict(node.attrib))
    def vector_batch(items,ancestors):
        if not items:return
        out=shallow(root)
        if definitions is not None:out.append(copy.deepcopy(definitions))
        parent=out
        for group in ancestors:
            child=shallow(group);parent.append(child);parent=child
        parent.extend(copy.deepcopy(n) for n in items)
        data=ET.tostring(out,encoding="utf-8")
        stream=skia.MemoryStream(data)
        dom=skia.SVGDOM.MakeFromStream(stream)
        if dom is None:fail("Skia rejected cinematic vector batch")
        dom.setContainerSize(skia.Size(width,height));dom.render(canvas)
    def draw_image(node,ancestors):
        if set(node.attrib)-{"x","y","width","height",XLINK+"href","href"}:
            fail("unsupported cinematic image attributes")
        uri=node.get(XLINK+"href",node.get("href",""))
        prefix="data:image/png;base64,"
        if not uri.startswith(prefix) or len(uri)>24*1024*1024:
            fail("cinematic image must be bounded inline PNG")
        data=base64.b64decode(uri[len(prefix):],validate=True)
        im=skia.Image.MakeFromEncoded(skia.Data.MakeWithCopy(data))
        if im is None or im.width()*im.height()>1600*1600:
            fail("invalid or oversized cinematic PNG plane")
        canvas.save()
        try:
            for g in ancestors:
                if set(g.attrib)-{"transform","clip-path"}:fail("unsupported image group attributes")
                transform=g.get("transform")
                if transform:
                    m=re.fullmatch(r"scale\(([0-9.eE+\-]+)\)",transform)
                    if m is None:fail("unsupported cinematic raster transform")
                    s=float(m.group(1))
                    if not math.isfinite(s) or s<=0:fail("invalid image scale")
                    canvas.scale(s,s)
                clip=g.get("clip-path")
                if clip:
                    m=re.fullmatch(r"url\(#([A-Za-z0-9_-]+)\)",clip)
                    if m is None or m.group(1) not in clips:fail("unsupported cinematic image clip")
                    canvas.clipRect(skia.Rect.MakeXYWH(*clips[m.group(1)]))
            xywh=tuple(float(node.attrib[k]) for k in ("x","y","width","height"))
            if not all(math.isfinite(v) for v in xywh) or min(xywh[2:])<=0:fail("invalid cinematic image bounds")
            canvas.drawImageRect(im,skia.Rect.MakeXYWH(*xywh),skia.SamplingOptions(skia.FilterMode.kLinear))
        finally:canvas.restore()
    def has_image(node):
        return any(v.tag==SVG+"image" for v in node.iter())
    def visit(parent,ancestors):
        batch=[]
        for node in parent:
            if node.tag in (SVG+"defs",SVG+"title"):continue
            if not has_image(node):batch.append(node);continue
            vector_batch(batch,ancestors);batch=[]
            if node.tag==SVG+"image":draw_image(node,ancestors)
            elif node.tag==SVG+"g":visit(node,[*ancestors,node])
            else:fail("unsupported cinematic image container")
        vector_batch(batch,ancestors)
    visit(root,[])
    result=surface.makeImageSnapshot().encodeToData(skia.kPNG,100)
    if result is None:fail("cinematic PNG encoding failed")
    return bytes(result)
