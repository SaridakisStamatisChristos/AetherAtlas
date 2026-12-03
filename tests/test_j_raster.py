import io
import numpy as np
from PIL import Image
from aetheratlas.cinematic import CinemaDisplay
from aetheratlas.globe import png_uri
from aetheratlas.render import rect,element,render_frame

def test_image_plane_paint_order_and_clip():
    rgb=np.zeros((10,10,4),dtype=np.uint8);rgb[:]=[255,0,0,255]
    image=element("image",x=0,y=0,width=50,height=50,**{"xlink:href":png_uri(rgb)})
    d=CinemaDisplay(100,100,"test",('<clipPath id="content"><rect x="10" y="10" width="30" height="30"/></clipPath>',),
        (rect(0,0,100,100,"#0000ff"),'<g transform="scale(2)"><g clip-path="url(#content)">'+image+'</g>'+rect(20,20,5,5,"#00ff00")+'</g>',))
    a=np.asarray(Image.open(io.BytesIO(render_frame(d))).convert("RGB"))
    assert tuple(a[10,10])==(0,0,255)
    assert tuple(a[30,30])==(255,0,0)
    assert tuple(a[43,43])==(0,255,0)
    assert tuple(a[85,85])==(0,0,255)
