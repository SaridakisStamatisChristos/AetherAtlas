"""Discrete historical state and independent film clock."""
import math
from bisect import bisect_right

from .project import fail


def year_text(year):
    return f"{1-year} BCE" if year<=0 else f"{year} CE"


def active(records,year):
    return [r for r in records if r.valid_from<=year and (r.valid_to is None or year<r.valid_to)]


def evaluate(track,frame):
    keys=track.keys
    i=bisect_right([k.frame for k in keys],frame)-1
    if i<0:
        return keys[0].value
    if frame==keys[i].frame or i==len(keys)-1 or keys[i+1].easing=="step":
        return keys[i].value
    a,b=keys[i:i+2]
    u=eased((frame-a.frame)/(b.frame-a.frame),b.easing)
    if track.target=="camera.zoom":
        return math.exp(math.log(a.value)*(1-u)+math.log(b.value)*u)
    if track.target=="camera.rotation":
        return a.value+((b.value-a.value+180)%360-180)*u
    return a.value+(b.value-a.value)*u


def state(project,frame):
    if type(frame) is not int or not 0<=frame<project.settings.frames:
        fail("frame outside film")
    scene=next(s for s in project.scenes if s.start_frame<=frame<s.end_frame)
    tracks={t.target:evaluate(t,frame) for t in scene.tracks}
    year=int(tracks.get("history.year",scene.year))
    return scene,year,tracks


def class_index(value,bins):
    if value is None:
        return None
    if value<bins[0] or value>bins[-1]:
        fail("value outside fixed classification range")
    return min(len(bins)-2,bisect_right(bins,value)-1)


def equal_bins(values,classes):
    present=[v for v in values if v is not None]
    if not present:
        return [0.,1.]
    lo,hi=min(present),max(present)
    if lo==hi:
        # Keep a nonzero, stable display domain for the constant series.
        d=max(abs(lo)*1e-6,1e-6)
        lo,hi=lo-d,hi+d
    return [lo+(hi-lo)*i/classes for i in range(classes)]+[hi]


def symbol_radius(value,maximum,max_radius):
    if value is None:
        return None
    if not 0<=value<=maximum or maximum<=0:
        fail("symbol value outside nonnegative scale")
    return max_radius*math.sqrt(value/maximum)

def eased(u,easing):
    if easing=="step":
        return 0.0
    if easing=="smoothstep":
        return u*u*(3-2*u)
    if easing=="cubic":
        return 4*u**3 if u<.5 else 1-(-2*u+2)**3/2
    return u


def camera_center(scene,frame):
    """Interpolate centers in projected space rather than longitude/latitude."""
    from .geo import project_xy, projection_key
    lon=next((t for t in scene.tracks if t.target=="camera.center_lon"),None)
    lat=next((t for t in scene.tracks if t.target=="camera.center_lat"),None)
    if not lon and not lat:
        return None
    w,s,e,n=scene.map.extent
    driver=lon or lat
    keys=driver.keys
    def at(i):
        return project_xy(lon.keys[i].value if lon else (w+e)/2,lat.keys[i].value if lat else (s+n)/2,
                          projection_key(scene.map),scene.map.central_meridian)
    i=bisect_right([k.frame for k in keys],frame)-1
    if i<0:
        return at(0)
    if i==len(keys)-1:
        return at(i)
    a,b=keys[i:i+2]
    u=eased((frame-a.frame)/(b.frame-a.frame),b.easing)
    x,y=at(i)
    X,Y=at(i+1)
    return (x+(X-x)*u,y+(Y-y)*u)

def snapshot_transition(scene,frame):
    """Visual-only blend of two exact snapshots; no interpolated geography."""
    track=next((t for t in scene.tracks if t.target=="history.year"),None)
    if track is None or not scene.snapshot_fade_frames:
        return None
    keys=[k for i,k in enumerate(track.keys) if i==0 or k.value!=track.keys[i-1].value]
    i=bisect_right([k.frame for k in keys],frame)-1
    if i<=0:
        return None
    start=keys[i].frame
    if frame>=start+scene.snapshot_fade_frames:
        return None
    return {"from_year":int(keys[i-1].value),"to_year":int(keys[i].value),
            "start_frame":start,"end_frame":start+scene.snapshot_fade_frames,
            "progress":(frame-start)/scene.snapshot_fade_frames}
