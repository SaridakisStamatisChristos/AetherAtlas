"""Transactional frame-addressed timeline editing.

A split preserves every evaluated frame. Only the interpolation interval
intersecting a cut is sampled at integer frames; other authored keys survive.
A cut through an active snapshot blend is explicitly rejected.
"""
import math
from .project import Project, Scene, Key, Track, fail
from .history import evaluate, camera_center, snapshot_transition
from .geo import transformers, project_xy, fit_camera, projection_key, domain

CENTER=("camera.center_lon","camera.center_lat")
KEY_CAP=10000

def find_track(scene,target):
    return next((t for t in scene.tracks if t.target==target),None)

def geo_center(scene,frame):
    point=camera_center(scene,frame)
    if point is None:
        cam=fit_camera(scene.map,960,540)
        point=(cam.cx,cam.cy)
    lon,lat=transformers(projection_key(scene.map))[1].transform(*point,errcheck=True)
    m=scene.map.central_meridian
    limit,cutoff=domain(projection_key(scene.map))
    if not (-limit-1e-7<=lon<=limit+1e-7 and -cutoff-1e-7<=lat<=cutoff+1e-7):
        fail("camera center cannot be represented in the selected projection")
    return (min(limit,max(-limit,lon))+m,min(cutoff,max(-cutoff,lat)))

def sampled_keys(track,start,end,cut):
    keys={k.frame:k.model_copy() for k in track.keys if start<=k.frame<end}
    # A track clamps before its first/after its last key. Preserve the clamped
    # value or the step value at the new scene start, if not already present.
    if start not in keys:
        keys[start]=Key(frame=start,value=evaluate(track,start),easing="step")
    for a,b in zip(track.keys,track.keys[1:]):
        if a.frame<cut<=b.frame and b.easing!="step":
            lo=max(start,a.frame+1)
            hi=min(end,b.frame)
            if hi-lo+len(keys)>KEY_CAP:
                fail("split would exceed keyframe budget; choose a cut at an authored key")
            for f in range(lo,hi):
                keys[f]=Key(frame=f,value=evaluate(track,f),easing="linear")
            break
    if len(keys)>KEY_CAP:
        fail("split exceeds keyframe budget")
    return sorted(keys.values(),key=lambda k:k.frame)

def split_project(project:Project,scene_id:str,cut:int,new_id:str)->Project:
    if type(cut) is not int or not isinstance(new_id,str):
        fail("invalid scene split parameters")
    source=next((s for s in project.scenes if s.id==scene_id),None)
    if source is None or not source.start_frame<cut<source.end_frame:
        fail("split frame must be inside selected scene")
    if any(s.id==new_id for s in project.scenes):
        fail("scene ID already exists")
    if snapshot_transition(source,cut):
        fail("cannot split through an active historical snapshot transition")
    halves=[]
    total_keys=sum(len(t.keys) for s in project.scenes if s.id!=scene_id for t in s.tracks)
    for start,end,id in ((source.start_frame,cut,source.id),(cut,source.end_frame,new_id)):
        part=source.model_copy(deep=True)
        part.id=id
        part.start_frame=start
        part.end_frame=end
        part.overlays=[o.model_copy(update={"start_frame":max(start,o.start_frame),"end_frame":min(end,o.end_frame),**({"animation_origin_frame":o.animation_origin_frame if o.animation_origin_frame is not None else o.start_frame} if o.type=="source-card" else {})})
                       for o in source.overlays if o.start_frame<end and o.end_frame>start]
        part.tracks=[]
        for t in source.tracks:
            if t.target in CENTER:
                continue
            keys=sampled_keys(t,start,end,cut)
            if t.target=="history.year":
                keys=[k for i,k in enumerate(keys) if i==0 or k.value!=keys[i-1].value]
                if len(keys)<2:
                    part.snapshot_fade_frames=0
            total_keys+=len(keys)
            if total_keys>100000:
                fail("split exceeds total project key budget")
            part.tracks.append(Track(target=t.target,keys=keys))
        axes=[find_track(source,t) for t in CENTER]
        driver=next((t for t in axes if t is not None),None)
        if driver is not None:
            times=sampled_keys(driver,start,end,cut)
            total_keys+=2*len(times)
            if total_keys>100000:
                fail("split exceeds total project key budget")
            existing={k.frame:i for i,k in enumerate(driver.keys)}
            coords=[[],[]]
            w,s,e,n=source.map.extent
            for key in times:
                if key.frame in existing:
                    i=existing[key.frame]
                    values=(axes[0].keys[i].value if axes[0] else (w+e)/2,
                            axes[1].keys[i].value if axes[1] else (s+n)/2)
                else:
                    values=geo_center(source,key.frame)
                    target=camera_center(source,key.frame)
                    actual=project_xy(*values,projection_key(source.map),source.map.central_meridian)
                    # Reject singular/inaccurate inverse reconstruction rather than
                    # shift a high-zoom camera or silently change its path.
                    zoom=find_track(source,"camera.zoom")
                    cam=fit_camera(source.map,3840,3840,evaluate(zoom,key.frame) if zoom else 1)
                    if math.dist(actual,target)*cam.scale>.01:
                        fail("split cannot preserve projected camera within .01 pixel")
                for i in range(2):
                    coords[i].append(Key(frame=key.frame,value=values[i],easing=key.easing))
            part.tracks.extend(Track(target=t,keys=keys) for t,keys in zip(CENTER,coords))
        halves.append(part)
    result=project.model_copy(deep=True)
    i=next(i for i,s in enumerate(result.scenes) if s.id==scene_id)
    result.scenes[i:i+1]=halves
    return Project.model_validate(result.model_dump(mode="json"))

def edit_project(project:Project,command:dict)->Project:
    """Validated key operations; paired center axes are atomic."""
    if not isinstance(command,dict):
        fail("timeline command must be an object")
    action=command.get("action")
    fields={"split":{"action","scene","frame","new_id"},
            "set":{"action","scene","frame","target","value","easing"},
            "set-center":{"action","scene","frame","lon","lat","easing"},
            "move":{"action","scene","frame","target","old"},
            "delete":{"action","scene","frame","target"}}
    if not isinstance(action,str) or action not in fields or set(command)!=fields[action]:
        fail("invalid timeline command fields")
    frame=command["frame"]
    if action=="split":
        return split_project(project,command["scene"],frame,command["new_id"])
    result=project.model_copy(deep=True)
    scene=next((s for s in result.scenes if s.id==command["scene"]),None)
    if scene is None or type(frame) is not int or not scene.start_frame<=frame<scene.end_frame:
        fail("timeline frame outside selected scene")
    target=command.get("target")
    if any(l.locked and target==l.id+".progress" for l in scene.layers):
        fail("unlock the route layer before editing its track")
    def put(t,at,value,easing):
        track=find_track(scene,t)
        key=Key(frame=at,value=value,easing=easing)
        if track is None:
            scene.tracks.append(Track(target=t,keys=[key]))
        else:
            track.keys=sorted([k for k in track.keys if k.frame!=at]+[key],key=lambda k:k.frame)
    if action in ("set","set-center"):
        easing=command["easing"]
        if action=="set-center" or target in CENTER:
            original=scene.model_copy(deep=True)
            lon,lat=geo_center(original,frame)
            if action=="set-center":
                lon,lat=command["lon"],command["lat"]
            elif target==CENTER[0]:
                lon=command["value"]
            else:
                lat=command["value"]
            existing=[find_track(scene,t) for t in CENTER]
            driver=next((t for t in existing if t is not None),None)
            if driver:
                for i,t in enumerate(CENTER):
                    if existing[i] is None:
                        w,s,e,n=scene.map.extent
                        default=(w+e)/2 if i==0 else (s+n)/2
                        scene.tracks.append(Track(target=t,keys=[Key(frame=k.frame,value=default,easing=k.easing) for k in driver.keys]))
            put(CENTER[0],frame,lon,easing)
            put(CENTER[1],frame,lat,easing)
        else:
            put(target,frame,command["value"],"step" if target=="history.year" else easing)
    else:
        targets=CENTER if target in CENTER else (target,)
        tracks=[t for t in scene.tracks if t.target in targets]
        if not tracks:
            fail("selected track does not exist")
        if action=="delete":
            for t in tracks:
                t.keys=[k for k in t.keys if k.frame!=frame]
            scene.tracks=[t for t in scene.tracks if t.keys]
        else:
            old=command["old"]
            if type(old) is not int:
                fail("invalid old keyframe")
            for t in tracks:
                key=next((k for k in t.keys if k.frame==old),None)
                if key is None or any(k.frame==frame and k.frame!=old for k in t.keys):
                    fail("missing key or destination already occupied")
                key.frame=frame
                t.keys.sort(key=lambda k:k.frame)
    return Project.model_validate(result.model_dump(mode="json"))
