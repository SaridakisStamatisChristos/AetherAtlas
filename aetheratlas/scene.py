"""Frame-addressed compiler: one display list for SVG, preview and video."""
from __future__ import annotations

import math
from dataclasses import dataclass
from collections import OrderedDict
from threading import RLock

from shapely import get_num_coordinates, coverage_is_valid
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .geo import Camera, GEOD, datasets_for, fit_camera, inverse_xy, parts, project_geometry, route_progress, seam_parts, projection_key, local_distortion
from .lod import SpatialRows, generalize, lod_bucket
from .history import active, eased, camera_center, class_index, equal_bins, snapshot_transition, state, symbol_radius, year_text
from .project import MAX_VERTICES, check_assets, fail, load_project, sha, canonical, validate_data_files, Project
from .render import THEMES, DisplayList, attrs, circle, coords_path, fit_text, font_supported, geometry_path, line, num, path, rect, text, text_width, texture

QUALIFIED={"approximate","disputed","illustrative","unknown"}


@dataclass(frozen=True)
class Pick:
    layer: str
    feature: str
    geometry: object


@dataclass(frozen=True)
class CompiledScene:
    display: DisplayList
    camera: Camera
    projection: str
    meridian: float
    picks: tuple[Pick,...]
    metadata: dict

    def hit(self,x,y):
        if not (self.camera.left<=x<=self.camera.right and self.camera.top<=y<=self.camera.bottom):
            fail("point outside map plate")
        lon,lat=inverse_xy(*self.camera.inverse(x,y),self.projection,self.meridian)
        query=Point(x,y)
        matches=[{"layer":p.layer,"feature":p.feature} for p in reversed(self.picks)
                 if p.geometry.distance(query)<=3]
        return {"longitude":lon,"latitude":lat,"features":matches}


class Atlas:
    """Load immutable project snapshot once. Per-projection caches bounded by project limits."""
    def __init__(self,workspace,project=None):
        if project is None:
            self.root,self.project=load_project(workspace)
        else:
            from pathlib import Path
            self.root=Path(workspace).resolve()
            self.project=Project.model_validate(project.model_dump(mode="json") if isinstance(project,Project) else project)
            validate_data_files(self.root,self.project)
        self.repairs=[]
        self.data=datasets_for(self.root,self.project,self.repairs)
        self.asset_hashes=check_assets()
        self.project_hash=sha(canonical(self.project))
        self.sources={s.id:s for s in self.project.sources}
        self.datasets={d.id:d for d in self.project.datasets}
        self._projection_cache=OrderedDict()
        self._grid_cache=OrderedDict()
        self._spatial_cache=OrderedDict()
        self._cache_lock=RLock()
        self._validate_history()

    def _validate_history(self):
        # Exclusive layers are checked for simultaneous spatial overlap in equal-area m².
        # Distinct claims intentionally remain independent.
        for scene in self.project.scenes:
            for layer in scene.layers:
                if layer.type!="territory" or len(layer.versions)<2:
                    continue
                # Intersect in seam-normalized source coordinates first. Different
                # subdivisions of an otherwise shared border cannot create sliver overlaps.
                shapes=[unary_union(list(seam_parts(self.data[v.dataset][v.feature_id].geometry)))
                        for v in layer.versions]
                index=STRtree(shapes)
                for i,g in enumerate(shapes):
                    a=layer.versions[i]
                    for j in index.query(g,predicate="intersects"):
                        j=int(j)
                        if j<=i:
                            continue
                        b=layer.versions[j]
                        overlap=(a.valid_to is None or b.valid_from<a.valid_to) and (b.valid_to is None or a.valid_from<b.valid_to)
                        if overlap and a.entity_id!=b.entity_id:
                            common=g.intersection(shapes[j])
                            if common.area<=0:
                                continue
                            area=sum(p.area for piece in parts(common) if piece.geom_type=="Polygon"
                                     for p in project_geometry(piece,"equal-earth",tolerance=.05))
                            if area>1.0:
                                fail("exclusive historical territories overlap above 1 m²")

    def projected(self,dataset,kind,meridian,tolerance=500.0):
        # Per-snapshot bounded LRU: never retain old Atlas objects through a global decorator.
        key=(dataset,kind,meridian,tolerance)
        with self._cache_lock:
            if key in self._projection_cache:
                self._projection_cache.move_to_end(key)
                return self._projection_cache[key][0]
            result=[]
            weight=0
            for f in self.data[dataset].values():
                geoms=tuple(project_geometry(f.geometry,kind,meridian,tolerance))
                weight+=sum(int(get_num_coordinates(g)) for g in geoms)
                if weight>MAX_VERTICES:
                    fail("projected dataset exceeds the bounded vertex budget")
                result.append((f.id,f.label,geoms))
            result=tuple(result)
            if any(f.partition for f in self.data[dataset].values()):
                cells=[g for _,_,geoms in result for g in geoms]
                if cells and not coverage_is_valid(cells):
                    fail("declared partition lost shared-edge topology under projection")
            while self._projection_cache and (len(self._projection_cache)>=4 or weight+sum(x[1] for x in self._projection_cache.values())>MAX_VERTICES):
                self._projection_cache.popitem(last=False)
            self._projection_cache[key]=(result,weight)
            return result

    def graticule(self,kind,meridian,interval,tolerance):
        key=(kind,meridian,interval,tolerance)
        with self._cache_lock:
            if key in self._grid_cache:
                self._grid_cache.move_to_end(key)
                return self._grid_cache[key]
            result=[]
            count=0
            for axis,values in (("lon",range(-180,181,interval)),("lat",range(-80,81,interval))):
                for v in values:
                    if axis=="lon" and v in (-180,180):
                        continue
                    coords=[(v,y) for y in range(-90,91,5)] if axis=="lon" else [(x,v) for x in range(-180,181,5)]
                    pieces=tuple(project_geometry(LineString(coords),kind,meridian,tolerance))
                    count+=sum(int(get_num_coordinates(g)) for g in pieces)
                    if count>250000:
                        fail("graticule exceeds projected vertex budget")
                    result.append((axis,v,pieces))
            self._grid_cache[key]=tuple(result)
            while len(self._grid_cache)>4:
                self._grid_cache.popitem(last=False)
            return self._grid_cache[key]

    def visible_projected(self,dataset,kind,meridian,tolerance,bounds,lod=0.):
        key=(dataset,kind,meridian,tolerance,lod)
        with self._cache_lock:
            if key not in self._spatial_cache:
                rows=self.projected(dataset,kind,meridian,tolerance)
                if lod:
                    rows=generalize(rows,lod,any(f.partition for f in self.data[dataset].values()))
                indexed=SpatialRows(rows)
                if indexed.weight>MAX_VERTICES:
                    fail("spatial index exceeds bounded vertex budget")
                while self._spatial_cache and (len(self._spatial_cache)>=4 or indexed.weight+sum(x.weight for x in self._spatial_cache.values())>MAX_VERTICES):
                    self._spatial_cache.popitem(last=False)
                self._spatial_cache[key]=indexed
            self._spatial_cache.move_to_end(key)
            return self._spatial_cache[key].query(bounds)

    def compile(self,frame,profile="native",*,transparent=False,lod_pixels=0.):
        p=self.project
        scene,year,tracks=state(p,frame)
        settings=p.settings
        width,height=settings.width,settings.height
        if profile in ("low","draft"):
            long,short=(640,360) if profile=="low" else (960,540)
            scale=min(1.,long/max(width,height),short/min(width,height))
            width,height=max(2,int(width*scale)//2*2),max(2,int(height*scale)//2*2)
        elif profile=="hd":
            scale=1920/max(width,height)
            width,height=int(width*scale)//2*2,int(height*scale)//2*2
        elif profile!="native":
            fail("unknown render profile")
        kind,meridian=projection_key(scene.map),scene.map.central_meridian
        theme=THEMES[settings.theme]
        camera=fit_camera(scene.map,width,height,tracks.get("camera.zoom",1),tracks.get("camera.rotation",0),
                          projected_center=camera_center(scene,frame),plate_bottom=.70 if theme.plate=="card" else None)
        # Bucket downward: at most 0.5 px sampled projected chord deviation.
        tolerance=2.0**math.floor(math.log2(.5/camera.scale))
        lod=lod_bucket(lod_pixels,camera.scale)
        k=min(width,height)/540
        x0,y0,x1,y1=camera.left,camera.top,camera.right,camera.bottom
        clip=box(x0,y0,x1,y1)
        corners=[camera.inverse(x,y) for x,y in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
        xmin,xmax=min(x for x,y in corners),max(x for x,y in corners)
        ymin,ymax=min(y for x,y in corners),max(y for x,y in corners)
        definitions=[f'<clipPath id="plate-clip">{rect(x0,y0,x1-x0,y1-y0,"white")}</clipPath>']
        surface=[] if transparent else [rect(0,0,width,height,theme.paper),*texture(theme,width,height,settings.seed)]
        if theme.plate=="card" and not transparent:
            surface.extend([rect(x0+5*k,y0+7*k,x1-x0,y1-y0,"#000000",opacity=".13"),
                            rect(x0-7*k,y0-7*k,x1-x0+14*k,y1-y0+14*k,"#FFF9ED",theme.coast,.5*k)])
        plate=[] if transparent else [rect(x0,y0,x1-x0,y1-y0,theme.sea)]
        picks=[]
        label_candidates=[]
        source_ids=set()
        statuses=set()
        legends=[]
        warnings=[]
        map_ids=[]
        selected_versions=[]
        transition=snapshot_transition(scene,frame)
        active_events=[]
        swatches=[]
        symbols=[]
        # Geographic graticule: real lon/lat lines, transformed and clipped.
        w,s,e,n=scene.map.extent
        interval=30 if e-w>100 else 10 if e-w>45 else 5 if e-w>15 else 2
        grid_labels=[]
        for axis,v,pieces in self.graticule(kind,meridian,interval,tolerance):
            candidates=[]
            for pp in pieces:
                a,b,c,d=pp.bounds
                if c<xmin or a>xmax or d<ymin or b>ymax:
                    continue
                q=camera.geometry(pp).intersection(clip)
                if q.is_empty:
                    continue
                plate.append(path(geometry_path(q),stroke=theme.grid,sw=.5*k,opacity=".65"))
                for part in parts(q):
                    if part.geom_type=="LineString":
                        for x,y in (part.coords[0],part.coords[-1]):
                            if (axis=="lon" and abs(y-y1)<.01) or (axis=="lat" and abs(x-x0)<.01):
                                candidates.append((x,y))
            if candidates:
                x,y=min(candidates,key=lambda p:(p[0],p[1]))
                suffix=("E" if v>0 else "W") if axis=="lon" else ("N" if v>0 else "S")
                label=f"{abs(v)}°"+(suffix if v else "")
                grid_labels.append((axis,x,y,label))
        claim_keys=sorted({(l.id,v.claim_group or v.entity_id,v.status) for l in scene.layers if l.type=="claim" for v in l.versions})
        claim_styles={key:(theme.palette[i%len(theme.palette)],1 if i%2==0 else -1,5+2*(i//2%3))
                      for i,key in enumerate(claim_keys)}
        claim_legend={}
        if len(claim_keys)>len(theme.palette)*6:
            warnings.append("claim style combinations repeat; refer to claim IDs and companion legend")

        def draw_geom(g,fill,stroke,layerid,featureid,label="",hatched=False,priority=0,alpha=1.0,selectable=True,hatch_style=None):
            group_start=len(plate)
            a,b,c,d=g.bounds
            if c<xmin or a>xmax or d<ymin or b>ymax:
                return
            q=camera.geometry(g).intersection(clip)
            if q.is_empty:
                return
            for piece in parts(q):
                if piece.geom_type=="Point":
                    plate.append(circle(piece.x,piece.y,3*k,stroke,theme.paper,.8*k))
                else:
                    d=geometry_path(piece)
                    plate.append(path(d,fill if piece.geom_type=="Polygon" else "none",stroke,.8*k,**({"fill_opacity":".28"} if hatch_style else {})))
                    if hatched and piece.geom_type=="Polygon":
                        # Actual intersection of diagonal hatch segments, not fake geometry.
                        a,b,c,d2=piece.bounds
                        slope,spacing=hatch_style or (-1,6)
                        step=max(spacing*k,1)
                        low=min(b-slope*a,b-slope*c,d2-slope*a,d2-slope*c)
                        high=max(b-slope*a,b-slope*c,d2-slope*a,d2-slope*c)
                        for offset in range(math.floor(low/step),math.ceil(high/step)+1):
                            v=offset*step
                            hatch=LineString([(a,v+slope*a),(c,v+slope*c)]).intersection(piece)
                            if not hatch.is_empty:
                                plate.append(path(geometry_path(hatch),stroke=stroke,sw=.65*k,opacity=".55"))
                if selectable:
                    picks.append(Pick(layerid,featureid,piece))
            if alpha!=1.0:
                plate[group_start:]=[f'<g opacity="{num(alpha)}">'+"".join(plate[group_start:])+"</g>"]
            if label and not q.is_empty and alpha>=.5:
                anchor=q.representative_point()
                label_candidates.append((priority,layerid+"/"+featureid,anchor.x,anchor.y,label))

        def add_dataset_sources(dataset):
            source_ids.update(self.datasets[dataset].source_ids)

        for layer in scene.layers:
            if not layer.visible:
                continue
            source_ids.update(layer.source_ids)
            if layer.type in ("geometry","choropleth"):
                add_dataset_sources(layer.dataset)
                vals={v.feature_id:v.value for v in active(layer.values,year)}
                bins=layer.bins if layer.classification=="manual" else equal_bins([v.value for v in layer.values],layer.classes)
                if layer.type=="choropleth":
                    statuses.add(layer.status)
                    legends.append(f"{layer.label or layer.id} • {layer.unit}")
                    for j,(lo,hi) in enumerate(zip(bins,bins[1:])):
                        color=theme.palette[round(j*(len(theme.palette)-1)/max(1,len(bins)-2))]
                        swatches.append((color,f"[{lo:.3g}–{hi:.3g}"+("]" if j==len(bins)-2 else ")")))
                    swatches.append((None,"No data"))
                else:
                    role=self.datasets[layer.dataset].role
                    if role=="modern-basemap":
                        map_ids.append(layer.label or "Modern physical land")
                    else:
                        statuses.add(layer.status)
                for fid,label,g in self.visible_projected(layer.dataset,kind,meridian,tolerance,(xmin,ymin,xmax,ymax),lod):
                    color=theme.land
                    stroke=theme.coast
                    missing=False
                    if layer.type=="choropleth":
                        idx=class_index(vals.get(fid),bins)
                        missing=idx is None
                        if idx is not None:
                            color=theme.palette[round(idx*(len(theme.palette)-1)/max(1,len(bins)-2))]
                    elif layer.dataset.startswith(("ne_50m_","ne_10m_")):
                        if layer.dataset.endswith("_lakes"):
                            color=theme.sea
                        elif "rivers_lake" in layer.dataset:
                            stroke=theme.accent
                        elif "admin_0" in layer.dataset:
                            color="none"
                            stroke=theme.accent
                    draw_geom(g,color,stroke,layer.id,fid,label,missing or (theme.texture=="engrave" and color!="none"),1)
            elif layer.type in ("territory","claim"):
                versions=active(layer.versions,year)
                if transition:
                    for ghost in active(layer.versions,transition["from_year"]):
                        if any(ghost.version_id==x.version_id for x in versions):
                            continue
                        statuses.add(ghost.status)
                        add_dataset_sources(ghost.dataset)
                        source_ids.update(ghost.source_ids)
                        geoms=next(gs for fid,_,gs in self.projected(ghost.dataset,kind,meridian,tolerance) if fid==ghost.feature_id)
                        style=claim_styles.get((layer.id,ghost.claim_group or ghost.entity_id,ghost.status))
                        if style:
                            claim_legend[(layer.id,ghost.claim_group or ghost.entity_id,ghost.status)]=style
                        for g in geoms:
                            draw_geom(g,style[0] if style else theme.palette[1],theme.ink if style else theme.accent,layer.id,ghost.version_id,"",
                                      ghost.status in QUALIFIED or layer.type=="claim",3,
                                      alpha=1-transition["progress"],selectable=False,hatch_style=style[1:] if style else None)
                missing=sorted({v.entity_id for v in layer.versions}-{v.entity_id for v in versions})
                if missing:
                    warnings.append(f"{layer.id}: no known snapshot for {', '.join(missing)} at {year_text(year)}")
                    statuses.add("unknown")
                for version in versions:
                    statuses.add(version.status)
                    selected_versions.append(version.model_dump(mode="json"))
                    add_dataset_sources(version.dataset)
                    source_ids.update(version.source_ids)
                    geoms=next(gs for fid,_,gs in self.projected(version.dataset,kind,meridian,tolerance) if fid==version.feature_id)
                    unchanged=transition and any(v.version_id==version.version_id for v in active(layer.versions,transition["from_year"]))
                    alpha=transition["progress"] if transition and not unchanged else 1.0
                    style=claim_styles.get((layer.id,version.claim_group or version.entity_id,version.status))
                    if style:
                        claim_legend[(layer.id,version.claim_group or version.entity_id,version.status)]=style
                    for g in geoms:
                        draw_geom(g,style[0] if style else theme.palette[1],theme.ink if style else theme.accent,layer.id,version.version_id,version.entity_id,
                                  version.status in QUALIFIED or layer.type=="claim",3,alpha=alpha,selectable=alpha>0,hatch_style=style[1:] if style else None)
            elif layer.type=="route":
                statuses.add(layer.status)
                step=min(100000.,max(1.,math.sqrt(8*6371000*tolerance)))
                route,dist=route_progress(layer.route,tracks.get(layer.id+".progress",layer.progress),layer.mode,step)
                legends.append(f"{layer.label or layer.id} • {layer.mode} • {layer.status} • {dist/1000:,.0f} km waypoint distance")
                if len(route)>1:
                    # Reuse the CRS84 short-edge unwrap; split at seam before projection.
                    from .geo import geometry
                    g=geometry({"type":"LineString","coordinates":[list(x) for x in route]})
                    visible_routes=[]
                    for pp in project_geometry(g,kind,meridian,tolerance):
                        q=camera.geometry(pp).intersection(clip)
                        for piece in parts(q):
                            if piece.geom_type!="LineString":
                                continue
                            d=geometry_path(piece)
                            plate.append(path(d,stroke=theme.paper,sw=4.8*k,opacity=".75"))
                            plate.append(path(d,stroke=theme.accent,sw=2.3*k,
                                              **({"stroke_dasharray":f"{5*k} {3*k}"} if layer.mode=="schematic" else {})))
                            visible_routes.append(piece)
                            picks.append(Pick(layer.id,layer.id,piece))
                    endpoint=list(project_geometry(Point(route[-1]),kind,meridian,tolerance))
                    if endpoint:
                        ex,ey=camera.forward(endpoint[0].x,endpoint[0].y)
                        for piece in visible_routes:
                            coords=list(piece.coords)
                            a,b=coords[-2],coords[-1]
                            if math.hypot(b[0]-ex,b[1]-ey)>0.1:
                                continue
                            angle=math.atan2(b[1]-a[1],b[0]-a[0])
                            v=8*k
                            arrow=[b,(b[0]-v*math.cos(angle-.45),b[1]-v*math.sin(angle-.45)),
                                   (b[0]-v*math.cos(angle+.45),b[1]-v*math.sin(angle+.45))]
                            plate.append(path(coords_path(arrow,True),fill=theme.accent))
                            break
            elif layer.type in ("points","symbols"):
                statuses.add(layer.status)
                if layer.type=="symbols":
                    legends.append(f"{layer.label or layer.id} • proportional area • {layer.unit} • miniature key; null omitted")
                    symbols.append({"layer":layer.id,"unit":layer.unit,"maximum":layer.max_value,"samples":[layer.max_value/4,layer.max_value]})
                for marker in layer.points:
                    for pp in project_geometry(Point(marker.coordinates),kind,meridian):
                        x,y=camera.forward(pp.x,pp.y)
                        r=3.5*k if layer.type=="points" else symbol_radius(marker.value,layer.max_value,20*k)
                        if r is None or r==0 or not (x0+r<=x<=x1-r and y0+r<=y<=y1-r):
                            continue
                        plate.append(circle(x,y,r+1.6*k,theme.paper))
                        plate.append(circle(x,y,r,theme.accent,theme.paper,.5*k,
                                            opacity=".8" if layer.type=="symbols" else "1"))
                        picks.append(Pick(layer.id,marker.id,Point(x,y).buffer(r)))
                        if marker.label:
                            label_candidates.append((marker.priority+10,layer.id+"/"+marker.id,x,y,marker.label))

        for event in scene.events:
            if event.year!=year:
                continue
            active_events.append(event.model_dump(mode="json"))
            source_ids.update(event.source_ids)
            statuses.add(event.status)
            if event.coordinates:
                for pp in project_geometry(Point(event.coordinates),kind,meridian,tolerance):
                    x,y=camera.forward(pp.x,pp.y)
                    if x0+9*k<=x<=x1-9*k and y0+9*k<=y<=y1-9*k:
                        plate.append(circle(x,y,8*k,"none",theme.accent,1.5*k))
                        plate.append(circle(x,y,3*k,theme.accent,theme.paper,.8*k))
                        picks.append(Pick("event",event.id,Point(x,y).buffer(8*k)))
                        label_candidates.append((30,"event/"+event.id,x,y,event.title))

        # Deterministic collision placement with viewport safety and diagnostics.
        occupied=[]
        hidden=[]
        duplicate_labels=[]
        placed_labels=[]
        cartography=[]
        distortion=None
        # Ground distance at the chosen location, not visual-pixel distance.
        try:
            bx,by=x0+13*k,y1-15*k
            length=100*k
            a=inverse_xy(*camera.inverse(bx,by),kind,meridian)
            b=inverse_xy(*camera.inverse(bx+length,by),kind,meridian)
            _,_,dist=GEOD.inv(*a,*b)
            if math.isfinite(dist) and dist>0:
                value=f"Approx. {dist/1000:,.0f} km" if dist>=1000 else f"Approx. {dist:,.0f} m"
                occupied.append((bx-5*k,by-17*k,bx+length+5*k,by+9*k))
                cartography.extend([rect(bx-5*k,by-17*k,length+10*k,26*k,theme.paper,opacity=".88"),
                                    line(bx,by,bx+length,by,theme.ink,1.3*k),
                                    line(bx,by-3*k,bx,by+3*k,theme.ink,1*k),
                                    line(bx+length,by-3*k,bx+length,by+3*k,theme.ink,1*k),
                                    text(bx+length/2,by-5*k,value,8*k,theme.ink,anchor="middle")])
        except (ValueError,RuntimeError):
            pass
        if scene.map.projection in ("albers","lambert-conformal","robinson","orthographic"):
            try:
                lon,lat=inverse_xy(camera.cx,camera.cy,kind,meridian)
                distortion=local_distortion(lon,lat,kind,meridian)
                # Local true-north direction in screen space, including camera rotation.
                angle=math.radians(distortion["north_convergence_degrees"]+camera.rotation)
                nx,ny=x1-18*k,y0+22*k
                occupied.append((nx-14*k,ny-20*k,nx+14*k,ny+20*k))
                cartography.extend([rect(nx-14*k,ny-20*k,28*k,40*k,theme.paper,opacity=".88"),line(nx,ny,nx+11*k*math.sin(angle),ny-11*k*math.cos(angle),theme.ink,1.4*k),text(nx,ny+15*k,"N",8*k,theme.ink,anchor="middle")])
                tag=f"Local E/N {distortion['east_scale']:.2f} / {distortion['north_scale']:.2f}"
                tw=text_width(tag,7*k)
                xx=x1-6*k-tw;yy=y0+52*k
                if xx>=x0 and yy+3*k<y1:
                    occupied.append((xx-3*k,yy-9*k,x1-3*k,yy+3*k))
                    cartography.extend([rect(xx-3*k,yy-9*k,tw+6*k,12*k,theme.paper,opacity=".88"),text(xx,yy,tag,7*k,theme.ink)])
            except (ValueError,RuntimeError):
                warnings.append("local distortion unavailable at camera centre")
        for priority,fid,x,y,label in sorted(label_candidates,key=lambda a:(-a[0],a[1],a[2],a[3])):
            if any(label==old_label and math.hypot(x-old_x,y-old_y)<=2*k for old_label,old_x,old_y in placed_labels):
                duplicate_labels.append(fid)
                continue
            size=11*k
            if not font_supported(label,theme.font):
                warnings.append(f"{fid}: glyph fallback")
            tw=text_width(label,size,theme.font)
            placed=False
            for xx,yy in ((x+9*k,y-7*k),(x-tw-9*k,y-7*k),(x+9*k,y+16*k),(x-tw-9*k,y+16*k),(x-tw/2,y-14*k)):
                bound=(xx-3*k,yy-size-3*k,xx+tw+3*k,yy+4*k)
                if not (x0<=bound[0] and y0<=bound[1] and bound[2]<=x1 and bound[3]<=y1):
                    continue
                if any(not (bound[2]<a or bound[0]>c or bound[3]<b or bound[1]>d) for a,b,c,d in occupied):
                    continue
                occupied.append(bound)
                plate.append(rect(bound[0],bound[1],bound[2]-bound[0],bound[3]-bound[1],theme.paper,opacity=".91",rx=num(2*k)))
                plate.append(text(xx,yy,label,size,theme.ink,theme.font))
                placed_labels.append((label,x,y))
                placed=True
                break
            if not placed:
                hidden.append(fid)

        # Secondary graticule labels never cover city/feature labels or scale.
        visible_grid=[]
        for axis,x,y,label in grid_labels:
            size=7.5*k
            tw=text_width(label,size)
            xx=x-tw/2 if axis=="lon" else x0+4*k
            yy=y1-3*k if axis=="lon" else y+size*.35
            bound=(xx-2*k,yy-size-2*k,xx+tw+2*k,yy+2*k)
            if not (x0<=bound[0] and y0<=bound[1] and bound[2]<=x1 and bound[3]<=y1):
                continue
            if any(not (bound[2]<a or bound[0]>c or bound[3]<b or bound[1]>d) for a,b,c,d in occupied):
                continue
            occupied.append(bound)
            cartography.extend([rect(bound[0],bound[1],bound[2]-bound[0],bound[3]-bound[1],theme.paper,opacity=".87"),
                                text(xx,yy,label,size,theme.muted)])
            visible_grid.append(label)
        plate.extend(cartography)
        surface.append('<g clip-path="url(#plate-clip)">'+"".join(plate)+"</g>")
        surface.append(rect(x0,y0,x1-x0,y1-y0,"none",theme.coast,.9*k))
        if theme.plate=="double":
            surface.append(rect(x0-3*k,y0-3*k,x1-x0+6*k,y1-y0+6*k,"none",theme.coast,.4*k))
        if height>width and theme.plate!="card":
            py=height*.735
            surface.append(line(x0,py,x1,py,theme.coast,.7*k))
            surface.append(text(x0,py+20*k,"FIELD NOTES / "+scene.id.upper(),10*k,theme.accent))
            entries=[(l.label or l.id,l.type,l.status) for l in scene.layers if l.visible and l.type!="geometry"][:3]
            for i,(name,typ,status) in enumerate(entries):
                yy=py+(42+25*i)*k
                surface.append(circle(x0+5*k,yy-3*k,3*k,theme.accent))
                name,ns=fit_text(name,12*k,(x1-x0)*.62,theme.font,8*k)
                surface.append(text(x0+15*k,yy,name,ns,theme.ink,theme.font))
                tag,ts=fit_text(typ.upper()+" · "+status.upper(),8*k,(x1-x0)*.32,"sans",6*k)
                surface.append(text(x1,yy,tag,ts,theme.muted,anchor="end"))
        # A dedicated source-note strip stays outside the geographic viewport.
        # Motion is frame-addressed, not a mutable animation state.
        source_card=next((o for o in scene.overlays if o.type=="source-card" and o.start_frame<=frame<o.end_frame),None)
        card_info=None
        if theme.plate=="card" and not transparent:
            top,bottom=height*.722,height*.842
            definitions.append(f'<clipPath id="source-note-clip">{rect(x0,top,x1-x0,bottom-top,"white")}</clipPath>')
            origin=(source_card.animation_origin_frame if source_card.animation_origin_frame is not None else source_card.start_frame) if source_card else frame
            phase=eased(min(1.,(frame-origin+1)/max(1,settings.fps//2)),"cubic") if source_card else 1.
            h=bottom-top-6*k
            cy=top+3*k-(1-phase)*h
            accent=theme.accent
            body=source_card.text if source_card else "Modern physical geography · editorial illustration"
            note=[]
            note.append(rect(x0+3*k,cy+3*k,x1-x0-6*k,h,"#000000",opacity=".12"))
            note.append(rect(x0,cy,x1-x0-5*k,h,theme.paper,theme.coast,.55*k))
            note.append(rect(x0,cy,3*k,h,accent))
            note.append(text(x0+11*k,cy+min(h*.28,12*k),"EDITORIAL SOURCE NOTE",8.5*k,accent))
            value,vs=fit_text(body,14*k,x1-x0-25*k,theme.font,8*k)
            if value!=body:
                warnings.append("full editorial source note retained in metadata")
            note.append(text(x0+11*k,cy+h*.63,value,vs,theme.ink,theme.font))
            refs=", ".join(source_card.source_ids) if source_card else "natural geography reference"
            refs,rs=fit_text("Source IDs: "+refs,8*k,x1-x0-25*k,"sans",6*k)
            note.append(text(x0+11*k,cy+h*.89,refs,rs,theme.muted))
            surface.append('<g clip-path="url(#source-note-clip)">'+"".join(note)+"</g>")
            if source_card:
                card_info={"id":source_card.id,"text":source_card.text,"source_ids":source_card.source_ids,"phase":phase}
        # Deliberate editorial hierarchy independent of map coordinates.
        title=next((o.text for o in scene.overlays if o.type=="title" and o.start_frame<=frame<o.end_frame),p.title)
        for overlay in scene.overlays:
            if overlay.start_frame<=frame<overlay.end_frame:
                source_ids.update(overlay.source_ids)
        is_historical=bool(scene.events) or any(l.type in ("territory","claim") for l in scene.layers) or "history.year" in tracks
        eyebrow="AETHER ATLAS  /  "+("HISTORICAL GEOGRAPHY" if is_historical else "GEOGRAPHIC STUDY")
        surface.append(text(x0,height*.065,eyebrow,9*k,theme.accent,"sans"))
        title,ts=fit_text(title,34*k,(x1-x0)*.96,theme.font,12*k)
        surface.append(text(x0,height*.135,title,ts,theme.ink,theme.font))
        surface.append(line(x0,height*.155,x1,height*.155,theme.coast,.6*k))
        event_summary=" · ".join(e["title"]+" ("+year_text(e["year"])+")" for e in active_events)
        if event_summary:
            event_text,es=fit_text(event_summary,9*k,x1-x0,"sans",7*k)
            surface.append(text(x0,height*.176,event_text,es,theme.ink))
        # Status gets its own line so truncating a long legend cannot hide uncertainty.
        qualification=" · ".join(sorted(statuses)).upper() or "PHYSICAL GEOGRAPHY"
        if map_ids:
            qualification="MODERN PHYSICAL REFERENCE · "+qualification
        if any(l.visible and l.dataset and l.dataset.startswith(("ne_50m_admin_0","ne_10m_admin_0")) for l in scene.layers):
            qualification+=" · MODERN DE FACTO ADMIN"
        if any(l.type=="claim" and l.visible for l in scene.layers):
            qualification+=" · HATCHED CLAIMS"
        if transition:
            qualification+=" · SNAPSHOT TRANSITION"
        qualifier,qs=fit_text(qualification,10*k,x1-x0,"sans",8*k)
        surface.append(text(x0,height*.857,qualifier,qs,theme.accent))
        legend=" • ".join(legends) or " • ".join(map_ids) or "Authored map plate"
        legend,ls=fit_text(legend,10*k,x1-x0,"sans",8*k)
        claim_entries=[{"layer":key[0],"group":key[1],"status":key[2],"fill":style[0],"slope":style[1],"spacing":style[2]}
                       for key,style in sorted(claim_legend.items())]
        display_swatches=[(color,lab,None,None) for color,lab in swatches]+[(v["fill"],v["group"]+" · "+v["status"],(v["slope"],v["spacing"]),None) for v in claim_entries]
        for entry in symbols:
            for i,value in enumerate(entry["samples"]):
                display_swatches.append((theme.accent,f"{value:g} {entry['unit']}",None,2+2*i))
        if display_swatches:
            surface.append(text(x0,height*.878,legend,ls,theme.ink))
            xx=x0
            sy=height*.898
            for color,lab,hatch,radius in display_swatches:
                tw=text_width(lab,8*k)
                if xx+tw+16*k>x1:
                    warnings.append("legend swatches exceed available width; full classification in metadata")
                    break
                if radius is not None:
                    surface.append(circle(xx+4.5*k,sy-3*k,radius*k,color,theme.ink,.3*k))
                else:
                    surface.append(rect(xx,sy-7*k,9*k,8*k,color or theme.paper,theme.coast,.5*k))
                    if color is None or hatch is not None:
                        slope,spacing=hatch or (-1,5)
                        nlines={5:3,7:2,9:1}[spacing]
                        for n in range(nlines):
                            left,right=xx+n*9*k/nlines,xx+(n+1)*9*k/nlines
                            surface.append(line(left,sy if slope!=1 else sy-7*k,right,sy-7*k if slope!=1 else sy,theme.ink,.4*k))
                surface.append(text(xx+12*k,sy,lab,8*k,theme.ink))
                xx+=tw+22*k
        else:
            surface.append(text(x0,height*.878,legend,ls,theme.ink))
        caption=next((o.text for o in scene.overlays if o.type=="caption" and o.start_frame<=frame<o.end_frame),"")
        if caption:
            caption_text,cs=fit_text(caption,10*k,x1-x0,"sans",8*k)
            if caption_text!=caption:
                warnings.append("caption shortened visually; full text in metadata/SRT")
            surface.append(text(x0,height*.921,caption_text,cs,theme.ink))
        year_label=year_text(year) if is_historical else "CRS84"
        footer=f"{scene.map.projection.upper()}  /  {year_label}  /  FRAME {frame+1:04d} OF {settings.frames:04d}"
        surface.append(text(x0,height*.944,footer,9*k,theme.muted))
        credits="Sources: "+"; ".join(self.sources[s].title for s in sorted(source_ids))
        full_credits=credits
        credits,cs=fit_text(credits,9*k,x1-x0,"sans",7*k)
        if credits!=full_credits:
            credits,cs=fit_text("Source IDs: "+", ".join(sorted(source_ids)),9*k,x1-x0,"sans",7*k)
            warnings.append("full source titles in companion metadata")
        surface.append(text(x0,height*.967,credits,cs,theme.muted))
        if theme.plate=="card":
            surface.append(text(x1,height*.065,"PLATE "+scene.id.upper(),9*k,theme.muted,anchor="end"))
        metadata={"project":p.id,"frame":frame,"scene":scene.id,"year":year,"year_label":year_text(year),
                  "source_ids":sorted(source_ids),"sources":[self.sources[s].model_dump(mode="json") for s in sorted(source_ids)],
                  "statuses":sorted(statuses),"selected_versions":selected_versions,"transition_artwork":transition,
                  "active_events":active_events,"classification_legend":swatches,"claim_legend":claim_entries,"symbol_legend":symbols,"grid_labels":visible_grid,"source_card":card_info,"evaluated_tracks":tracks,
                  "visible_layers":[{"id":l.id,"type":l.type,"status":l.status,"locked":l.locked,"source_ids":l.source_ids,"dataset":l.dataset} for l in scene.layers if l.visible],
                  "caption":caption,"hidden_labels":hidden,"duplicate_labels":duplicate_labels,"warnings":warnings,"projection_sample_tolerance_m":tolerance,
                  "geometry_repairs":self.repairs,"lod_pixels_requested":lod_pixels,"lod_projected_metres":lod,"projection":scene.map.projection,"projection_key":kind,"local_distortion":distortion,"camera":{"cx":camera.cx,"cy":camera.cy,"scale":camera.scale,"rotation":camera.rotation},
                  "project_sha256":self.project_hash,"asset_sha256":self.asset_hashes,
                  "data_sha256":{d.id:d.sha256 for d in p.datasets},"profile":profile,
                  "width":width,"height":height,"fps":settings.fps,"transparent":transparent}
        display=DisplayList(width,height,p.title,tuple(definitions),tuple(surface))
        metadata["display_sha256"]=sha(display.svg())
        return CompiledScene(display,camera,kind,meridian,tuple(picks),metadata)


def compile_scene(workspace,frame,profile="native"):
    return Atlas(workspace).compile(frame,profile)
