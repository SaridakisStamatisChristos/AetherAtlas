"""Original editorial archive artwork. No copied archival document or photograph."""
from __future__ import annotations
import math
from .render import rect,line,text,fit_text,circle,path,element,num
from .globe import globe_elements,png_uri

PAPER="#eadfc5";INK="#344651";FADED="#9e8e75";GOLD="#b58a54"

def label(x,y,s,size,width,color=INK,kind="sans"):
    s,size=fit_text(s,size,width,kind,minimum=max(8,size*.5))
    return text(x,y,s,size,color,kind)

def phase(local):
    u=max(0.,min(1.,local/24.))
    return u*u*(3-2*u)

def sheet(x,y,w,h,angle):
    return f'<g transform="rotate({num(angle)} {num(x+w/2)} {num(y+h/2)})">'+rect(x+5,y+7,w,h,"#0a1c26",opacity=".4")+rect(x,y,w,h,PAPER,"#c4b397",1)+"</g>"

def paper_marks(x,y,w,h):
    # Bounded deterministic original fibre and ruled-paper motif.
    e=[]
    for i in range(32):
        px=x+8+((i*73+19)%193)/193*(w-16)
        py=y+8+((i*47+7)%181)/181*(h-16)
        e.append(line(px,py,min(x+w-4,px+3+i%7),py+.35,FADED,.4,opacity=".20"))
    return e

def archive_elements(W,H,top,bottom,shot,local,camera,photo=None):
    t=phase(local);portrait=H>W;w=min(W-96,(bottom-top)*1.45);h=min(bottom-top-30,w*(1.12 if portrait else .74))
    x=(W-w)/2;y=(top+bottom-h)/2
    e=[];style=shot.archive_style
    if style=="document-stack":
        for i in (2,1):
            shift=(1-t)*i*20
            e.append(sheet(x-i*10+shift,y-i*5,w,h,i*2.7))
        # Optional visual-only motion echoes: no geography or text smeared.
        for i in range(shot.overlay_motion_blur,0,-1):
            old=phase(max(0,local-i))
            if old!=t:e.append(rect(x+(1-old)*22,y-8,w,h,"none","#ddc59b",1,opacity=".16"))
        e.append(sheet(x+(1-t)*22,y,w,h,0))
        x+=(1-t)*22
    else:e.append(sheet(x,y,w,h,0))
    e.extend(paper_marks(x,y,w,h))
    e.extend([label(x+18,y+25,"EDITORIAL STUDY / ORIGINAL GRAPHIC",11,w-36,"#865b3c"),
              line(x+18,y+35,x+w-18,y+35,GOLD,.8)])
    inset_r=min(w*(.34 if portrait else .24),(h-86)*.43)
    if style=="photo-frame" and photo is not None:
        rgba=photo
        ph,pw=rgba.shape[:2]
        k=min((w-52)/pw,(h-100)/ph)
        iw,ih=pw*k,ph*k;px=x+(w-iw)/2;py=y+45+(h-100-ih)/2
        e.append(rect(px-5,py-5,iw+10,ih+10,"#fff9e9",FADED,1))
        e.append(element("image",x=px,y=py,width=iw,height=ih,**{"xlink:href":png_uri(rgba)}))
        e.append(label(x+18,y+h-36,"USER-SUPPLIED IMAGE · SOURCE DECLARED",10,w-36))
    elif style=="timeline":
        yy=y+h*.51;left=x+30;right=x+w-30
        e.extend([line(left,yy,right,yy,INK,2),line(left,yy,left+(right-left)*t,yy,"#b17040",3)])
        for i in range(5):
            xx=left+(right-left)*i/4
            e.append(circle(xx,yy,4.5,PAPER,INK,1))
            e.append(text(xx,yy+22,str(i+1).zfill(2),10,INK,anchor="middle"))
        e.append(circle(left+(right-left)*t,yy,7,"#b17040",INK,.7))
        e.append(label(x+18,y+65,"Authored shot progression",20,w-36,kind="serif"))
        e.append(label(x+18,y+h-40,"No historical dates inferred by this timeline.",11,w-36))
    else:
        px=x+w/2;py=y+h*.53
        if style=="photo-frame":
            e.append(rect(px-inset_r-9,py-inset_r-9,2*inset_r+18,2*inset_r+18,"#fff9e9",FADED,.8))
        g,_=globe_elements(px,py,inset_r*(.88+.12*t),camera["longitude"],camera["latitude"],camera["roll"],
            routes=[r.coordinates for r in shot.routes],markers=[],resolution=320,style="engraved" if style=="engraved-route" else "cinematic")
        e.extend(g)
        e.append(label(x+18,y+h-36,"ILLUSTRATIVE MAP PLATE · MODERN LAND",10,w-36))
    e.append(rect(x+12,y+h-23,w-24,12,"none","#aa7b51",.7))
    e.append(label(x+17,y+h-14,"NOT AN AUTHENTIC ARCHIVAL DOCUMENT",8,w-34,"#865b3c"))
    return e,{"archive_style":style,"artwork":"original editorial reconstruction; not authentic archive",
              "decorative_motion_phase":t,"overlay_motion_blur_samples":shot.overlay_motion_blur,
              "user_photo":photo is not None}
