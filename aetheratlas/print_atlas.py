"""Deterministic physical-size vector print atlases, independent map insets.

Skia emits PDF directly from the shared SVG vector display list. pypdf is
optional and adds explicit PDF trim/bleed boxes and independent structure QA.
All text is outlined using the already licensed bundled fonts.
"""
from pathlib import Path
import math
import re
import os
import shutil
import tempfile
from dataclasses import dataclass
from io import BytesIO
from pydantic import Field,model_validator
from typing import Literal
from .project import StrictModel,Number,canonical,atomic_write,file_sha,fail
from .scene import Atlas
from .history import state
from .geo import GEOD,inverse_xy
from .render import DisplayList,rect,line,text,text_width,fit_text,num

PT=72/25.4
PAPER={"A4":(210,297),"A3":(297,420)}
INK="#253746"
MUTED="#50616e"
ACCENT="#8b5835"

class Plate(StrictModel):
    frame:int=Field(ge=0)
    title:str=Field(default="",max_length=160)
    inset_extent:list[Number]|None=Field(default=None,min_length=4,max_length=4)

class PrintPlan(StrictModel):
    size:Literal["A4","A3"]="A4"
    orientation:Literal["portrait","landscape"]="portrait"
    bleed_mm:Number=Field(default=3,ge=0,le=10)
    margin_mm:Number=Field(default=12,ge=8,le=30)
    plates:list[Plate]=Field(min_length=1,max_length=40)

@dataclass(frozen=True)
class Page:
    kind:str
    display:DisplayList
    info:dict

def wrap(value,width,size=9):
    # Wrap on words, and split long unbroken source locators. Never elide
    # source metadata or let it extend beyond the physical content area.
    lines=[]
    current=""
    for word in value.split():
        trial=(current+" "+word).strip()
        if text_width(trial,size)<=width:
            current=trial
            continue
        if current:
            lines.append(current);current=""
        part=""
        for char in word:
            if part and text_width(part+char,size)>width:
                lines.append(part);part=""
            part+=char
        current=part
    if current:
        lines.append(current)
    return lines or [""]

def namespace(value,prefix):
    return re.sub(r'id="([^"]+)"',lambda m:'id="'+prefix+m.group(1)+'"',re.sub(r'url\(#([^\)]+)\)',lambda m:'url(#'+prefix+m.group(1)+')',value))

def embed(compiled,box,prefix,definitions,elements):
    x,y,w,h=box
    d=compiled.display
    scale=round(min(w/d.width,h/d.height),10)
    x+=(w-d.width*scale)/2
    definitions.extend(namespace(v,prefix) for v in d.definitions)
    elements.append(f'<g transform="translate({num(x)} {num(y)}) scale({scale:.10f})">'+
                    "".join(namespace(v,prefix) for v in d.elements)+"</g>")
    return scale

def physical_scale(compiled,scale,max_bar_points):
    cam=compiled.camera
    x=(cam.left+cam.right)/2;y=(cam.top+cam.bottom)/2
    span=min(100.,(cam.right-cam.left)*.5,max_bar_points/scale)
    try:
        a=inverse_xy(*cam.inverse(x-span/2,y),compiled.projection,compiled.meridian)
        b=inverse_xy(*cam.inverse(x+span/2,y),compiled.projection,compiled.meridian)
        center=inverse_xy(*cam.inverse(x,y),compiled.projection,compiled.meridian)
        _,_,distance=GEOD.inv(*a,*b)
        mm=span*scale/PT
        if not (math.isfinite(distance) and distance>0 and mm>0):
            return None
        return {"ratio":distance/(mm/1000),"ground_metres":distance,"bar_mm":mm,
                "reference_lon_lat":list(center),"method":"WGS84 geodesic across local centre horizontal span; print at actual size"}
    except (ValueError,RuntimeError):
        return None

def scale_line(elements,scale,x,y,width):
    if scale is None:
        elements.append(text(x,y,"Local centre scale unavailable at this projection position.",8,MUTED))
        return
    bar=scale["bar_mm"]*PT
    # The physical bar is the same length as the sampled centre span on this page.
    ground=scale["ground_metres"]
    elements.extend([line(x,y-3,x+bar,y-3,INK,1.1),line(x,y-6,x,y,INK,.7),line(x+bar,y-6,x+bar,y,INK,.7)])
    caption=f"Approx. 1:{scale['ratio']:,.0f} · {ground/1000:,.2f} km · local centre"
    caption,size=fit_text(caption,8,width-bar-9,"sans",6)
    elements.append(text(x+bar+8,y,caption,size,MUTED))

def build_pages(atlas,plan):
    plan=plan if isinstance(plan,PrintPlan) else PrintPlan.model_validate(plan)
    pw,ph=PAPER[plan.size]
    if plan.orientation=="landscape":
        pw,ph=ph,pw
    bleed=plan.bleed_mm*PT
    w,h=pw*PT+2*bleed,ph*PT+2*bleed
    m=bleed+plan.margin_mm*PT
    cw=w-2*m;bottom=h-m
    pages=[];used={};index=[]
    index_capacity=max(1,int((bottom-(m+58)-28)//25))
    index_count=math.ceil(len(plan.plates)/index_capacity)
    def shell(title,number):
        elements=[rect(0,0,w,h,"#ffffff"),rect(bleed,bleed,w-2*bleed,5,ACCENT)]
        elements.append(text(m,m+9,"AETHER ATLAS  /  PRINT EDITION",9,ACCENT))
        value,size=fit_text(title,21,cw,"serif",12)
        elements.append(text(m,m+34,value,size,INK,"serif"))
        elements.append(line(m,m+43,w-m,m+43,"#bcc8cf",.6))
        elements.append(line(m,bottom-13,w-m,bottom-13,"#bcc8cf",.6))
        elements.append(text(m,bottom,"Print at actual size (100%) · "+plan.size,8,MUTED))
        elements.append(text(w-m,bottom,str(number),8,MUTED,anchor="end"))
        if bleed>=2*PT:
            for x in (bleed,w-bleed):
                for y,sign in ((bleed,-1),(h-bleed,1)):
                    elements.append(line(x,y+sign*.5*PT,x,y+sign*(plan.bleed_mm-.4)*PT,INK,.3))
            for y in (bleed,h-bleed):
                for x,sign in ((bleed,-1),(w-bleed,1)):
                    elements.append(line(x+sign*.5*PT,y,x+sign*(plan.bleed_mm-.4)*PT,y,INK,.3))
        return elements
    def page(kind,title,definitions,elements,info):
        return Page(kind,DisplayList(w,h,title,tuple(definitions),tuple(elements)),info)
    for i,plate in enumerate(plan.plates):
        if plate.frame>=atlas.project.settings.frames:
            fail("print plate frame outside project")
        scene,_,_=state(atlas.project,plate.frame)
        comp=atlas.compile(plate.frame,"native")
        title=plate.title or f"{atlas.project.title} / {scene.id}"
        number=i+1+index_count
        definitions=[];elements=shell(title,number)
        top=m+53;usable=bottom-top-28
        main_h=usable*.60 if plate.inset_extent is not None else usable-32
        s=embed(comp,(m,top,cw,main_h),"main-",definitions,elements)
        actual_h=comp.display.height*s
        main_scale=physical_scale(comp,s,cw*.35)
        scale_line(elements,main_scale,m,top+actual_h+11,cw)
        extent="Extent [W,S,E,N]: "+", ".join(f"{v:.4f}" for v in scene.map.extent)
        elements.append(text(m,top+actual_h+24,extent,8,MUTED))
        ids=set(comp.metadata["source_ids"]);inset_info=None
        if plate.inset_extent is not None:
            raw=atlas.project.model_dump(mode="json")
            target=next(z for z in raw["scenes"] if z["id"]==scene.id)
            target["map"]["extent"]=plate.inset_extent
            target["tracks"]=[t for t in target["tracks"] if not t["target"].startswith("camera.")]
            raw["settings"].update(width=960,height=540)
            inset=Atlas(atlas.root,raw).compile(plate.frame,"native")
            itop=top+actual_h+45;ih=min(usable-actual_h-65,cw*.57*540/960)
            iw=min(cw*.57,ih*960/540)
            elements.append(text(m,itop-3,"INSET / INDEPENDENT EXTENT",8,ACCENT))
            si=embed(inset,(m,itop,iw,ih),"inset-",definitions,elements)
            inset_scale=physical_scale(inset,si,iw*.35)
            scale_line(elements,inset_scale,m,itop+inset.display.height*si+10,iw)
            note_x=m+iw+12;note_w=cw-iw-12
            yy=itop+12
            for value in ["Inset geographic extent",", ".join(f"{v:.4f}" for v in plate.inset_extent),
                          "Projection: "+scene.map.projection,"Scale is local, not global."]:
                for ln in wrap(value,note_w,8):
                    elements.append(text(note_x,yy,ln,8,MUTED));yy+=11
            ids.update(inset.metadata["source_ids"])
            inset_info={"extent":plate.inset_extent,"scale":inset_scale,"display_sha256":inset.metadata["display_sha256"]}
        if plate.inset_extent is None and top+actual_h+100<bottom-24:
            yy=top+actual_h+47
            elements.append(text(m,yy,"MAP NOTES / SOURCE INDEX",9,ACCENT));yy+=15
            notes=[f"Projection: {scene.map.projection} · Frame {plate.frame}", "Visible layers: "+", ".join(l.label or l.id for l in scene.layers if l.visible), "Source IDs: "+", ".join(sorted(ids)), "Scale is local and is valid only when printed at actual size."]
            for note in notes:
                for ln in wrap(note,cw,9):
                    if yy>bottom-24:
                        break
                    elements.append(text(m,yy,ln,9,MUTED));yy+=13
        for sid in sorted(ids):
            used.setdefault(sid,[]).append(number)
        info={"kind":"map","page":number,"title":title,"frame":plate.frame,"scene":scene.id,
              "extent":scene.map.extent,"projection":scene.map.projection,"local_scale":main_scale,"inset":inset_info,
              "source_ids":sorted(ids),"display_sha256":comp.metadata["display_sha256"]}
        pages.append(page("map",title,definitions,elements,info))
        index.append(info)
    index_pages=[]
    for i in range(index_count):
        idx_elements=shell("Map index" if i==0 else "Map index / continued",i+1)
        y=m+58
        entries=index[i*index_capacity:(i+1)*index_capacity]
        for item in entries:
            title,size=fit_text(f"{item['page']:02d}  {item['title']}",10,cw,"sans",6)
            idx_elements.append(text(m,y,title,size,INK))
            y+=11
            coord=f"Frame {item['frame']} · {item['projection']} · "+", ".join(f"{v:.2f}" for v in item["extent"])
            coord,size=fit_text(coord,9,cw,"sans",5.5)
            idx_elements.append(text(m+8,y,coord,size,MUTED));y+=13
        index_pages.append(page("index","Map index",[],idx_elements,{"kind":"index","page":i+1,"entries":entries}))
    all_pages=[*index_pages,*pages]
    # Source appendix includes full wrapped provenance and page index.
    number=len(all_pages)+1
    elements=shell("Source appendix",number);y=m+60;records=[]
    def flush():
        nonlocal number,elements,y,records
        all_pages.append(page("sources","Source appendix",[],elements,{"kind":"sources","page":number,"source_ids":records}))
        if len(all_pages)>100:
            fail("print atlas exceeds 100-page budget")
        number+=1;elements=shell("Source appendix / continued",number);y=m+60;records=[]
    for sid,refs in sorted(used.items()):
        source=atlas.sources[sid]
        lines=[f"{sid} · Plates {', '.join(map(str,refs))}",source.title,
               "Rights: "+source.rights,"Locator: "+source.locator]
        for label in ("author","published","accessed","page","notes"):
            value=getattr(source,label)
            if value:
                lines.append(label.capitalize()+": "+value)
        for j,value in enumerate(lines):
            for ln in wrap(value,cw,9):
                if y+13>bottom-22:
                    flush()
                if sid not in records:
                    records.append(sid)
                elements.append(text(m,y,ln,9,ACCENT if j==0 else INK));y+=12
        y+=8
    if not records:
        elements.append(text(m,y,"No source IDs on selected plates.",10,MUTED))
    flush()
    return all_pages,{"trim_mm":[pw,ph],"media_mm":[pw+2*plan.bleed_mm,ph+2*plan.bleed_mm],
                     "bleed_mm":plan.bleed_mm,"margin_mm":plan.margin_mm,"page_count":len(all_pages),
                     "project_sha256":atlas.project_hash,"plan":plan.model_dump(mode="json"),
                     "sources":[atlas.sources[sid].model_dump(mode="json") for sid in sorted(used)],
                     "fonts":"Bundled Noto Sans/Serif outlines; OFL license, text not searchable in PDF"}

def pdf_bytes(pages,meta):
    import skia
    from pypdf import PdfReader,PdfWriter,Transformation
    from pypdf.generic import RectangleObject
    stream=skia.DynamicMemoryWStream()
    metadata=skia.PDF.Metadata();metadata.fTitle="AetherAtlas print atlas";metadata.fCreator="AetherAtlas"
    doc=skia.PDF.MakeDocument(stream,metadata)
    if doc is None:
        fail("Skia PDF document unavailable")
    for page in pages:
        d=page.display
        canvas=doc.beginPage(d.width,d.height)
        raw=d.svg();src=skia.MemoryStream(raw);dom=skia.SVGDOM.MakeFromStream(src)
        if dom is None:
            fail("Skia rejected print SVG")
        dom.setContainerSize(skia.Size(d.width,d.height))
        dom.render(canvas)
        doc.endPage()
    doc.close()
    reader=PdfReader(BytesIO(bytes(stream.detachAsData())))
    writer=PdfWriter()
    bleed=meta["bleed_mm"]*PT
    raster_count=0
    for p,d in zip(reader.pages,pages):
        w,h=d.display.width,d.display.height
        # Skia rounds the PDF media dimensions to integer points. Restore
        # exact ISO physical size and translate its bottom-left coordinates
        # so the rendered top-left layout and actual-scale lengths agree.
        original_h=float(p.mediabox.height)
        if abs(h-original_h)>1e-8:
            p.add_transformation(Transformation().translate(0,h-original_h))
        p.mediabox=RectangleObject([0,0,w,h])
        p.cropbox=RectangleObject([0,0,w,h])
        p.trimbox=RectangleObject([bleed,bleed,w-bleed,h-bleed])
        p.bleedbox=RectangleObject([0,0,w,h])
        raster_count+=len(p.images)
        writer.add_page(p)
    if len(writer.pages)!=len(pages):
        fail("PDF page count differs from print plan")
    writer.add_metadata({"/Title":"AetherAtlas print atlas","/Creator":"AetherAtlas","/Producer":"Skia/PDF + pypdf"})
    buffer=BytesIO();writer.write(buffer)
    return buffer.getvalue(),raster_count

def export(workspace,destination,plan=None):
    atlas=workspace if isinstance(workspace,Atlas) else Atlas(workspace)
    if plan is None:
        plan=PrintPlan(plates=[Plate(frame=s.start_frame) for s in atlas.project.scenes])
    pages,meta=build_pages(atlas,plan)
    destination=Path(destination).resolve()
    if destination.exists():
        fail("print destination already exists")
    destination.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-print-",dir=destination.parent))
    try:
        data,raster_count=pdf_bytes(pages,meta)
        atomic_write(stage/"atlas.pdf",data)
        meta["pdf_sha256"]=file_sha(stage/"atlas.pdf")
        meta["pdf_raster_image_objects"]=raster_count
        records=[]
        for i,p in enumerate(pages,1):
            d=p.display
            # Explicit physical units in SVG; the viewBox is in points.
            raw=d.svg().decode("utf-8").replace(f'width="{d.width}" height="{d.height}"',f'width="{d.width}pt" height="{d.height}pt"',1)
            name=f"page-{i:03d}.svg"
            atomic_write(stage/name,raw.encode("utf-8"))
            records.append({**p.info,"file":name,"sha256":file_sha(stage/name)})
        meta["pages"]=records
        atomic_write(stage/"print.json",canonical(meta))
        if destination.exists():
            fail("print destination appeared during export")
        os.rename(stage,destination)
        return meta
    finally:
        if stage.exists():
            shutil.rmtree(stage)
