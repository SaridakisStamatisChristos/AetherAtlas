"""Shared vector renderer for quantitative maps, charts, flows and density."""
from __future__ import annotations
import csv,io,os,tempfile,shutil,math
from pathlib import Path
from shapely import affinity
from .project import canonical,sha,atomic_write,file_sha,fail
from .render import DisplayList,rect,line,circle,path,geometry_path,text,fit_text,num,render_frame
from .quantitative import report,AnalysisStore

INK="#253746";MUTED="#526573";PAPER="#f1f3f5";WHITE="#ffffff";ACCENT="#156d8b";GRID="#d9e1e6"

def label(x,y,s,size,width,color=INK,kind="sans"):
    s,size=fit_text(str(s),size,width,kind,minimum=9)
    return text(x,y,s,size,color,kind)

def number(v):
    return "N/A" if v is None else f"{v:.6g}"

def panel(elements,x,y,w,h,title,subtitle=""):
    elements.extend([rect(x,y,w,h,WHITE,GRID,1),label(x+18,y+28,title,21,w-36)])
    if subtitle: elements.append(label(x+18,y+49,subtitle,12,w-36,MUTED))

def mapper(bounds,x,y,w,h):
    a,b,c,d=bounds
    s=min(w/(c-a),h/(d-b))
    ox=x+(w-(c-a)*s)/2-a*s;oy=y+(h-(d-b)*s)/2+d*s
    return s,ox,oy

def thematic_map(elements,doc,r,rows,x,y,w,h,when):
    panel(elements,x,y,w,h,f"Regional rates / {when}",r["thematic"]["unit"]+" · EPSG:6933 equal-area")
    s,ox,oy=mapper(doc.extent,x+22,y+70,w-44,h-155)
    lookup={v["region"]:v for v in rows}
    for f in sorted(doc.regions.features,key=lambda f:f.id):
        if f.id not in lookup: continue
        row=lookup[f.id];idx=row["class"]
        color=r["thematic"]["missing_color"] if idx is None else r["thematic"]["colors"][idx]
        g=affinity.affine_transform(doc.regions.shape(f),[s,0,0,-s,ox,oy])
        selected=f.id==r["query"]["selected"]
        elements.append(path(geometry_path(g),fill=color,stroke="#1d3443" if selected else "#ffffff",sw=3 if selected else 1.4))
        p=g.representative_point()
        # White underlay makes label readable with any of the palette choices.
        elements.append(rect(p.x-38,p.y-13,76,29,WHITE,opacity=".88"))
        elements.append(text(p.x,p.y-1,f.id[:13],10,INK,anchor="middle"))
        elements.append(text(p.x,p.y+11,number(row["value"]),10,INK,anchor="middle"))
    bins=r["thematic"]["bins"];colors=r["thematic"]["colors"]
    n=len(colors)+1;ww=(w-44)/max(1,n)
    for i,color in enumerate([*colors,r["thematic"]["missing_color"]]):
        px=x+22+i*ww;py=y+h-63
        elements.append(rect(px,py,ww-3,12,color))
        value="missing" if i==len(colors) else number(bins[i])+" – "+number(bins[i+1])
        elements.append(label(px,py+27,value,11,ww-4,MUTED))
    elements.append(label(x+22,y+h-14,"Fixed all-time classes; intervals upper-exclusive except final.",11,w-44,MUTED))

def chart(elements,r,x,y,w,h,series=False):
    title="Selected region · "+str(r["query"]["selected"]) if series else "Current slice · regional values"
    panel(elements,x,y,w,h,title,r["thematic"]["unit"]+" · common fixed axis, zero included")
    rows=r["series"] if series else r["rows"]
    lo,hi=r["axis_range"];l=x+65;rr=x+w-25;t=y+72;bt=y+h-50
    yy=lambda v:bt-(v-lo)/(hi-lo)*(bt-t)
    for i in range(5):
        v=lo+(hi-lo)*i/4;py=yy(v)
        elements.extend([line(l,py,rr,py,GRID),text(l-8,py+4,number(v),10,MUTED,anchor="end")])
    elements.append(line(l,yy(0),rr,yy(0),INK,1))
    if not rows:return
    step=(rr-l)/len(rows);prev=None
    for i,row in enumerate(rows):
        xx=l+(i+.5)*step
        v=row["value"]
        if series:
            # Time axis is proportional to actual numeric time, not observation index.
            first,last=rows[0]["time"],rows[-1]["time"]
            xx=(l+rr)/2 if first==last else l+(row["time"]-first)/(last-first)*(rr-l)
        if v is None:
            elements.append(text(xx,bt+14,"N/A",9,MUTED,anchor="middle"));prev=None
        elif series:
            if prev is not None: elements.append(line(prev[0],prev[1],xx,yy(v),ACCENT,2))
            elements.append(circle(xx,yy(v),4,ACCENT));prev=(xx,yy(v))
        else:
            color=ACCENT if row["region"]==r["query"]["selected"] else "#8fb9cb"
            elements.append(rect(xx-min(22,step*.35),min(yy(0),yy(v)),2*min(22,step*.35),abs(yy(v)-yy(0)),color))
            if v==0: elements.append(circle(xx,yy(0),3,color))
        if v is not None and row["uncertainty"] is not None:
            a,b=row["uncertainty"];elements.extend([line(xx,yy(a),xx,yy(b),INK,1.5),line(xx-4,yy(a),xx+4,yy(a),INK),line(xx-4,yy(b),xx+4,yy(b),INK)])
        if len(rows)<=12 or i in (0,len(rows)-1) or i%max(1,len(rows)//8)==0:
            elements.append(text(xx,bt+29,str(row["time"] if series else row["region"])[:12],10,MUTED,anchor="middle"))

def flow_panel(elements,flow,x,y,w,h):
    panel(elements,x,y,w,h,"Directed flow network",f"{flow['unit']} · schematic {flow['layout']} links · fixed max {number(flow['fixed_max'])}")
    pos=flow["positions"];pts=list(pos.values())
    a,b=min(v[0] for v in pts),min(v[1] for v in pts);c,d=max(v[0] for v in pts),max(v[1] for v in pts)
    pad=max(c-a,d-b,1)*.15
    s,ox,oy=mapper([a-pad,b-pad,c+pad,d+pad],x+30,y+70,w-60,h-115)
    xy={k:(s*v[0]+ox,oy-s*v[1]) for k,v in pos.items()}
    for e in flow["edges"]:
        if e["weight"] is None or e["weight"]==0: continue
        ax,ay=xy[e["origin"]];bx,by=xy[e["destination"]]
        sw=12*e["width_fraction"]
        if e["origin"]==e["destination"] or (ax==bx and ay==by):
            # A distinct loop radius for each stable parallel lane.
            radius=20+8*abs(e["lane"])+5*(e["lane"]>0)
            q=(ax+radius,ay-radius)
            p=(ax,ay-7);end=(ax+7,ay)
            cmd=f"M{num(p[0])} {num(p[1])} Q{num(ax-radius)} {num(ay-radius*2)} {num(q[0])} {num(q[1])} Q{num(ax+radius*2)} {num(ay+radius)} {num(end[0])} {num(end[1])}"
            tangent=(end[0]-(ax+radius*2),end[1]-(ay+radius))
        else:
            dx,dy=bx-ax,by-ay;length=math.hypot(dx,dy)
            # Same canonical normal regardless of directed endpoint order.
            sign=1 if e["origin"]<e["destination"] else -1
            q=((ax+bx)/2-dy/length*sign*22*e["lane"],(ay+by)/2+dx/length*sign*22*e["lane"])
            tx,ty=bx-q[0],by-q[1];mag=math.hypot(tx,ty)
            end=(bx-8*tx/mag,by-8*ty/mag)
            tangent=(end[0]-q[0],end[1]-q[1])
            cmd=f"M{num(ax)} {num(ay)} Q{num(q[0])} {num(q[1])} {num(end[0])} {num(end[1])}"
        elements.append(path(cmd,stroke=ACCENT,sw=sw,opacity=".70"))
        mag=math.hypot(*tangent)
        if mag:
            ux,uy=tangent[0]/mag,tangent[1]/mag;size=max(4.,sw*.8)
            ex,ey=end
            arrow=f"M{num(ex)} {num(ey)} L{num(ex-ux*size-uy*size*.6)} {num(ey-uy*size+ux*size*.6)} L{num(ex-ux*size+uy*size*.6)} {num(ey-uy*size-ux*size*.6)} Z"
            elements.append(path(arrow,fill=ACCENT))
    for node in flow["nodes"]:
        px,py=xy[node["id"]];elements.extend([circle(px,py,6,WHITE,INK,2),text(px,py-12,node["label"][:20],12,INK,anchor="middle")])
    missing=sum(e["weight"] is None for e in flow["edges"]);zero=sum(e["weight"]==0 for e in flow["edges"])
    elements.append(label(x+18,y+h-15,f"Width = 12 px × weight / max; {missing} missing, {zero} zero (not drawn).",11,w-36,MUTED))

def density_panel(elements,d,x,y,w,h):
    panel(elements,x,y,w,h,"Gaussian density · static layer",f"{d['unit']} · bandwidth {number(d['bandwidth_m'])} m · {d['edge_policy']}")
    x0,y0,x1,y1=d["bounds"];s,ox,oy=mapper(d["bounds"],x+24,y+70,w-48,h-155)
    dx=(x1-x0)/d["nx"];dy=(y1-y0)/d["ny"]
    colors=["#edf4f7","#c7e1e8","#8fc5d2","#4c9fb4","#176b85"]
    for j,row in enumerate(d["values"]):
        for i,v in enumerate(row):
            idx=min(4,int(5*v/d["maximum"])) if d["maximum"] else 0
            elements.append(rect(ox+(x0+i*dx)*s,oy-(y0+(j+1)*dy)*s,dx*s,dy*s,colors[idx]))
    for i,color in enumerate(colors):
        ww=(w-48)/5;elements.extend([rect(x+24+i*ww,y+h-61,ww-2,12,color),label(x+24+i*ww,y+h-34,number(d["maximum"]*i/5),11,ww-2,MUTED)])
    elements.append(label(x+24,y+h-14,f"0–{number(d['maximum'])} {d['unit']}; retained {number(d['retained_mass'])} / input {number(d['input_mass'])} {d['weight_unit']}",11,w-48,MUTED))

def display(doc,r):
    if len(r["rows"])>100 or (r.get("flow") and (len(r["flow"]["nodes"])>100 or len(r["flow"]["edges"])>500)):
        fail("figure exceeds readable region/network cap; narrow inputs (tabular report remains available)")
    width=1600;height=1210 if ("flow" in r or "density" in r) else 830
    elements=[rect(0,0,width,height,PAPER),rect(0,0,width,8,ACCENT),label(30,48,doc.title,32,1540,kind="serif"),
              label(30,77,doc.qualification,14,1540,MUTED),label(30,103,"QUANTITATIVE LAB · fixed classes and axis · "+r["input_sha256"][:16],13,1540,ACCENT)]
    thematic_map(elements,doc,r,r["rows"],30,120,760,350,r["query"]["time"])
    if r["query"]["compare_time"] is not None:
        thematic_map(elements,doc,r,r["comparison"],810,120,760,350,r["query"]["compare_time"])
    else:chart(elements,r,810,120,760,350)
    chart(elements,r,30,490,760,320)
    chart(elements,r,810,490,760,320,series=True)
    if "flow" in r: flow_panel(elements,r["flow"],30,830,760,350)
    if "density" in r: density_panel(elements,r["density"],810 if "flow" in r else 30,830,760,350)
    return DisplayList(width,height,doc.title,(),tuple(elements))

def csv_bytes(rows):
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=["region","time","numerator","denominator","value","missing_reason","class","uncertainty_low","uncertainty_high","source_ids"],lineterminator="\n")
    writer.writeheader()
    for r in rows:
        rec={k:r[k] for k in ("region","time","numerator","denominator","value","missing_reason","class")}
        rec.update(uncertainty_low=r["uncertainty"][0] if r["uncertainty"] else None,uncertainty_high=r["uncertainty"][1] if r["uncertainty"] else None,source_ids=";".join(r["source_ids"]))
        writer.writerow(rec)
    return stream.getvalue().encode("utf-8")

def export(doc,q,destination):
    r=report(doc,q);disp=display(doc,r)
    dest=Path(destination).resolve()
    if dest.exists(): fail("analysis output exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".atlas-analysis-",dir=dest.parent))
    try:
        blobs={"analysis.json":canonical(doc),"report.json":canonical(r),"current.csv":csv_bytes(r["rows"]),
               "comparison.csv":csv_bytes(r["comparison"]),"series.csv":csv_bytes(r["series"]),
               "figure.svg":render_frame(disp,"svg"),"figure.png":render_frame(disp,"png")}
        for name,raw in blobs.items():atomic_write(stage/name,raw)
        manifest={"schema_version":1,"input_sha256":r["input_sha256"],"query":r["query"],
                  "files":{k:{"sha256":sha(v),"bytes":len(v)} for k,v in sorted(blobs.items())}}
        atomic_write(stage/"manifest.json",canonical(manifest))
        if dest.exists():fail("analysis output appeared during export")
        os.rename(stage,dest)
        return manifest
    finally:
        if stage.exists():shutil.rmtree(stage)
