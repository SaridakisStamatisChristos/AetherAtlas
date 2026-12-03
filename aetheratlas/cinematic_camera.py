"""Frame-addressed bounded cubic Hermite camera tracks with explicit cuts."""
from __future__ import annotations
import math
from pydantic import Field,model_validator
from typing import Literal
from .project import StrictModel,Number,fail

class CameraKey(StrictModel):
    frame:int=Field(ge=0,le=54000)
    longitude:Number=Field(ge=-180,le=180)
    latitude:Number=Field(ge=-90,le=90)
    roll:Number=Field(default=0.,ge=-360,le=360)
    zoom:Number=Field(default=1.,ge=.25,le=4.)
    easing:Literal["spline","smooth","linear","cut"]="spline"

class CameraTrack(StrictModel):
    keys:list[CameraKey]=Field(min_length=1,max_length=1000)
    @model_validator(mode="after")
    def valid(self):
        if self.keys[0].frame!=0 or any(a.frame>=b.frame for a,b in zip(self.keys,self.keys[1:])):
            fail("camera keys must start at zero and strictly increase")
        return self

def unwrap(v):
    out=[v[0]]
    for a,b in zip(v,v[1:]):out.append(out[-1]+(b-a+180)%360-180)
    return out

def tangents(xs,ys):
    """Monotonicity-preserving harmonic slopes; zero at extrema."""
    ds=[(b-a)/(t-s) for a,b,s,t in zip(ys,ys[1:],xs,xs[1:])]
    if not ds:return [0.]
    m=[0.]
    for i,(a,b) in enumerate(zip(ds,ds[1:]),1):
        if a*b<=0:m.append(0.)
        else:
            h0=xs[i]-xs[i-1];h1=xs[i+1]-xs[i]
            w1=2*h1+h0;w2=h1+2*h0
            m.append((w1+w2)/(w1/a+w2/b))
    return m+[0.]

def sample(track,frame):
    if type(frame) is not int or frame<0:fail("camera frame must be a nonnegative integer")
    keys=track.keys
    def output(k):return {x:getattr(k,x) for x in ("longitude","latitude","roll","zoom")}
    if frame>=keys[-1].frame:return output(keys[-1])
    import bisect
    xs=[k.frame for k in keys];i=bisect.bisect_right(xs,frame)-1
    a,b=keys[i:i+2]
    if frame==a.frame or b.easing=="cut":return output(a)
    h=b.frame-a.frame;t=(frame-a.frame)/h
    result={}
    for attr in ("longitude","latitude","roll","zoom"):
        ys=[getattr(k,attr) for k in keys]
        if attr in ("longitude","roll"):ys=unwrap(ys)
        if attr=="zoom":ys=[math.log(v) for v in ys]
        x,y=ys[i:i+2]
        if b.easing=="linear":v=x+(y-x)*t
        elif b.easing=="smooth":v=x+(y-x)*t*t*(3-2*t)
        else:
            m=tangents(xs,ys)
            v=(2*t**3-3*t*t+1)*x+(t**3-2*t*t+t)*h*m[i]+(-2*t**3+3*t*t)*y+(t**3-t*t)*h*m[i+1]
            v=max(min(x,y),min(max(x,y),v))
        if attr in ("longitude","roll"):v=(v+180)%360-180
        if attr=="zoom":v=math.exp(v)
        result[attr]=v
    return result
