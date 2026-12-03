"""Actual renders and contact sheet for scoped quality inspection."""
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
from aetheratlas.demo import EXAMPLES,create_example
from aetheratlas.scene import Atlas
from aetheratlas.render import render_frame

out=Path("verification-output")
out.mkdir(exist_ok=True)
sheet=Image.new("RGB",(1200,900),"#17212b")
draw=ImageDraw.Draw(sheet)
for i,name in enumerate(EXAMPLES):
    root=create_example(out/name,name,seconds=2)
    a=Atlas(root)
    frame=a.project.settings.frames-1
    sc=a.compile(frame,"draft")
    png=out/(name+".png")
    png.write_bytes(render_frame(sc.display))
    (out/(name+".svg")).write_bytes(render_frame(sc.display,"svg"))
    thumb=ImageOps.contain(Image.open(png),(584,270))
    x=(i%2)*600+(600-thumb.width)//2
    y=(i//2)*300
    sheet.paste(thumb,(x,y))
    draw.text(((i%2)*600+12,y+275),name,fill="white")
sheet.save(out/"contact-sheet.png")
