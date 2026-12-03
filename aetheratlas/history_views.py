"""Explicit evidence-query snapshots through the existing Atlas renderer."""
from __future__ import annotations

from pathlib import Path
import tempfile
import shutil
import os
import re
from .project import Project,ASSETS,canonical,sha,file_sha,atomic_write,fail,MAX_DATA,MAX_JSON
from .evidence import EvidenceGraph,Query
from .history_store import LabStore
from .scene import Atlas
from .demo import NE
from .render import DisplayList,render_frame,text,rect,line,fit_text,num

def namespace(s,prefix):
    return re.sub(r'id="([^"]+)"',lambda m:'id="'+prefix+m.group(1)+'"',re.sub(r'url\(#([^\)]+)\)',lambda m:'url(#'+prefix+m.group(1)+')',s))

def build_snapshot(root,graph,query,view,claims,extent):
    root.mkdir(parents=True)
    (root/"datasets").mkdir()
    shutil.copyfile(ASSETS/"land.geojson",root/"datasets/land.geojson")
    sources={s.id:s.model_dump(mode="json") for s in graph.lab.sources}
    base_id="history-physical-base"
    while base_id in sources:
        base_id+="-x"
        if len(base_id)>96:
            fail("source identifier collision")
    sources[base_id]={**NE,"id":base_id}
    datasets=[{"id":"base","path":"datasets/land.geojson","sha256":file_sha(root/"datasets/land.geojson"),"source_ids":[base_id],"role":"modern-basemap"}]
    layers=[{"id":"land","type":"geometry","dataset":"base","role":"modern-basemap","status":"documented"}]
    used={base_id}
    points={};point_sources=set();region_ids=set()
    def point(id,coords,label,sids):
        if coords is None or not sids:
            return
        key="p-"+sha(canonical([id,coords]))[:24]
        points[key]={"id":key,"coordinates":coords,"label":label[:160],"priority":10}
        point_sources.update(sids)
    for row in claims:
        a=row["assertion"]
        used.update(s["id"] for s in row["sources"])
        if row["missing_assertion_evidence"]:
            continue
        for endpoint in (row["subject"],row["object"]):
            if endpoint is None:
                continue
            n=endpoint["record"];sid=endpoint["source_ids"]
            if endpoint["kind"]=="place":
                point(n["id"],n["coordinates"],n["label"],sid)
                continue
            node=graph.nodes[n["id"]]
            if endpoint["date_match"]=="disjoint":
                continue
            # Unknown temporal geometry is always qualified. A claim may
            # locate a modern point but it is never historical-site accuracy.
            point(node.id,node.coordinates,node.title,node.source_ids)
            for pid in node.place_ids:
                p=graph.places[pid]
                point(p.id,p.coordinates,p.label,p.source_ids)
            raw=graph.raw_region(node)
            if raw is None or node.id in region_ids or not node.source_ids:
                continue
            region_ids.add(node.id)
            fid="region-"+sha(canonical(node.id))[:24]
            fc={"type":"FeatureCollection","features":[{"type":"Feature","id":fid,"geometry":raw,
                 "properties":{"name":node.title[:160]}}]}
            path=f"datasets/{fid}.geojson";data=canonical(fc)
            atomic_write(root/path,data)
            ids=sorted(set(node.source_ids+a["source_ids"]))
            # A static thematic query snapshot, not an asserted year-wide
            # historical territory. Always qualified, even sourced.
            status="illustrative" if node.status=="illustrative" else "disputed" if node.status=="disputed" or a["status"]=="disputed" else "unknown" if endpoint["date_match"]=="unknown" else "approximate"
            datasets.append({"id":fid,"path":path,"sha256":sha(data),"role":"illustrative" if status=="illustrative" else "thematic","source_ids":ids})
            layers.append({"id":fid,"type":"geometry","dataset":fid,"role":"illustrative" if status=="illustrative" else "thematic",
                           "status":status,"label":node.title[:160],"source_ids":ids})
    if points:
        layers.append({"id":"query-points","type":"points","status":"approximate","label":"Location anchors, not reconstructed limits",
                       "points":list(points.values()),"source_ids":sorted(point_sources)})
        used.update(point_sources)
    used.update(s for d in datasets for s in d["source_ids"])
    year=query.date.earliest.year
    label=query.date.earliest.original
    if query.date.latest:
        label+=" – "+query.date.latest.original
    # The year in the existing renderer's footer is only the display anchor.
    # The exact day/calendar selection and all claim matches are in the manifest.
    caption=f"QUERY SNAPSHOT · {label[:120]} · {query.date.earliest.calendar} · no historical extent inferred"
    title=(view["title"]+" / "+graph.lab.title)[:160]
    project=Project.model_validate({"id":"evidence-snapshot","title":title,
        "settings":{"width":960,"height":540,"frames":24,"fps":24,"theme":"editorial-dossier"},
        "sources":[sources[s] for s in sorted(used)],"datasets":datasets,
        "scenes":[{"id":"query","start_frame":0,"end_frame":24,"year":year,
                   "map":{"extent":extent},"layers":layers,
                   "overlays":[{"id":"qualification","type":"caption","text":caption,"start_frame":0,"end_frame":24,"source_ids":sorted(used)}]}]})
    atomic_write(root/"project.json",canonical(project))
    c=Atlas(root).compile(0,"native")
    atomic_write(root/"map.svg",render_frame(c.display,"svg"))
    atomic_write(root/"map.png",render_frame(c.display,"png"))
    atomic_write(root/"map.png.json",canonical({**c.metadata,"historical_query":query.model_dump(mode="json"),
                  "qualification":"Static evidence query. Year footer is a display anchor; no assertion of year-wide validity."}))
    return c

def comparison(graph,query,views,compiled):
    n=len(views);cols=min(n,2);rows=(n+cols-1)//cols
    width=1600 if cols==2 else 1000
    panel_w=(width-64-20*(cols-1))/cols;panel_h=680
    height=int(172+rows*panel_h)
    paper="#f5f0e5";ink="#263945";muted="#53636b";accent="#865b42"
    definitions=[];elements=[rect(0,0,width,height,paper),rect(0,0,width,8,accent)]
    name,size=fit_text(graph.lab.title,34,width-64,"serif",18)
    elements.append(text(32,50,name,size,ink,"serif"))
    elements.append(text(32,78,"SOURCE COMPARISON  /  Authored accounts, not adjudicated truth",16,accent))
    date=query.date.earliest.original+((" – "+query.date.latest.original) if query.date.latest else "")
    label,size=fit_text(date+" · "+query.date.earliest.calendar,width/95,width-64,"sans",11)
    elements.append(text(32,102,label,size,muted))
    coverage,size=fit_text(graph.lab.coverage_note,14,width-64,"sans",11)
    elements.append(text(32,124,coverage,size,muted))
    for i,((view,claims),c) in enumerate(zip(views,compiled)):
        x=32+(i%cols)*(panel_w+20);y=145+(i//cols)*panel_h
        elements.append(rect(x,y,panel_w,panel_h-18,"#ffffff","#d2c8b7",1))
        title,size=fit_text(view["title"],23,panel_w-24,"serif",13)
        elements.append(text(x+12,y+30,title,size,ink,"serif"))
        d=c.display;scale=min((panel_w-24)/d.width,390/d.height)
        dx=x+(panel_w-d.width*scale)/2;dy=y+43
        prefix=f"v{i}-"
        definitions.extend(namespace(v,prefix) for v in d.definitions)
        elements.append(f'<g transform="translate({num(dx)} {num(dy)}) scale({scale:.10f})">'+
                        "".join(namespace(v,prefix) for v in d.elements)+"</g>")
        top=y+442
        elements.append(line(x+12,top,x+panel_w-12,top,"#d2c8b7",1))
        elements.append(text(x+12,top+20,"ATTRIBUTED CLAIMS",13,accent))
        # Prioritize disputes in the visual summary. Every claim, including
        # non-displayed entries, remains in evidence.json.
        ordered=sorted(claims,key=lambda r:(not bool(r["assertion"]["dispute_group"]),r["assertion"]["id"]))
        yy=top+43
        for row in ordered[:4]:
            a=row["assertion"];obj=a["literal"] or (row["object"]["record"].get("title") or row["object"]["record"].get("label"))
            title=f"{a['relation']} · {obj}"
            val,size=fit_text(title,17,panel_w-24,"sans",11)
            elements.append(text(x+12,yy,val,size,ink));yy+=17
            ref=f"{row['date_match'].upper()} date match · {a['status']} · "+(", ".join(a["source_ids"]) or "MISSING EVIDENCE")
            val,size=fit_text(ref,12,panel_w-24,"sans",9)
            elements.append(text(x+12,yy,val,size,muted));yy+=24
        if not ordered:
            elements.append(text(x+12,yy,"No matching attributed claims.",16,muted))
        if len(ordered)>4:
            elements.append(text(x+12,y+650,f"+ {len(ordered)-4} more claims in evidence.json",12,accent))
    elements.append(text(32,height-12,"Modern physical geography · No historical boundaries inferred · Full source inventory and query in evidence.json",12,muted))
    return DisplayList(width,height,graph.lab.title,tuple(definitions),tuple(elements))

def export_views(workspace,destination,query):
    store=LabStore(workspace)
    lab,revision=store.snapshot()
    graph=EvidenceGraph(lab)
    q=query if isinstance(query,Query) else Query.model_validate(query)
    if q.date is None or (q.date.latest is not None and (q.date.latest.year!=q.date.earliest.year or q.date.latest.calendar!=q.date.earliest.calendar)):
        fail("visual snapshot needs one explicit nominal year/calendar; broader queries remain available in the evidence table")
    if q.include_disjoint:
        fail("disjoint claims are audit-only and cannot be rendered as evidence")
    if q.bounds is None or q.bounds[0]>=q.bounds[2]:
        fail("visual snapshot needs a non-dateline-crossing explicit CRS84 map extent")
    report=graph.query(q)
    views=[(v["view"],v["claims"]) for v in report["views"]]
    if not views:
        views=[({"id":"no-match","title":"No matching claims"},[])]
    if len(views)>4 or report["claim_count"]>1000:
        fail("export at most four views and 1000 claims; narrow the query")
    dest=Path(destination).resolve()
    if dest.exists():
        fail("historical view destination exists")
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".history-view-",dir=dest.parent))
    try:
        compiled=[]
        for i,(v,claims) in enumerate(views):
            compiled.append(build_snapshot(stage/f"view-{i+1:02d}",graph,q,v,claims,q.bounds))
        disp=comparison(graph,q,views,compiled)
        atomic_write(stage/"comparison.svg",render_frame(disp,"svg"))
        atomic_write(stage/"comparison.png",render_frame(disp,"png"))
        atomic_write(stage/"evidence.json",canonical(report))
        atomic_write(stage/"audit.json",canonical(graph.audit()))
        bib=["# Source bibliography","",lab.coverage_note,"","All factual claims are attributed; rights declarations are not legal verification.",""]
        for s in sorted(lab.sources,key=lambda x:x.id):
            bib.extend([f"## {s.id}: {s.title}",f"Author: {s.author or 'Not recorded'}",f"Locator: {s.locator}",
                        f"Rights: {s.rights}",f"Accessed: {s.accessed or 'Not recorded'}",s.notes,""])
        atomic_write(stage/"bibliography.md","\n".join(bib).encode("utf-8"))
        files={str(p.relative_to(stage)).replace(os.sep,"/"):{"sha256":file_sha(p),"bytes":p.stat().st_size} for p in sorted(stage.rglob("*")) if p.is_file()}
        if sum(x["bytes"] for x in files.values())>MAX_DATA:
            fail("historical view export exceeds byte budget")
        manifest={"schema_version":1,"lab_sha256":sha(canonical(lab)),"query":q.model_dump(mode="json"),
                  "views":[v["id"] for v,_ in views],"files":files,
                  "qualification":"Static query snapshots with explicit date range, not inferred historical year-long validity. Modern basemap is a physical reference."}
        if len(canonical(manifest))>MAX_JSON:
            fail("historical view manifest exceeds budget")
        atomic_write(stage/"manifest.json",canonical(manifest))
        if file_sha(store.root/"lab.json")!=revision or dest.exists():
            fail("historical source or destination changed during export")
        os.rename(stage,dest)
        return manifest
    finally:
        if stage.exists():
            shutil.rmtree(stage)
