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

# All five themes, both aspect ratios, with identical geographic inputs where
# possible. The dossier uses its actual sourced event and source-card example.
from aetheratlas.render import THEMES
theme_sheet=Image.new("RGB",(1500,1000),"#17212b")
labels=ImageDraw.Draw(theme_sheet)
for i,theme in enumerate(THEMES):
    root=out/("archival-dossier" if theme=="editorial-dossier" else "mediterranean-passages")
    base=Atlas(root)
    for aspect,(w,h) in (("landscape",(960,540)),("portrait",(540,960))):
        raw=base.project.model_dump(mode="json")
        raw["settings"].update(theme=theme,width=w,height=h)
        atlas=Atlas(root,raw)
        compiled=atlas.compile(atlas.project.settings.frames-1,"native")
        stem=f"theme-{theme}-{aspect}"
        png=out/(stem+".png")
        png.write_bytes(render_frame(compiled.display))
        (out/(stem+".svg")).write_bytes(render_frame(compiled.display,"svg"))
        thumb=ImageOps.contain(Image.open(png),(300,445))
        row=0 if aspect=="landscape" else 1
        x=i*300+(300-thumb.width)//2
        y=row*500+(460-thumb.height)//2
        theme_sheet.paste(thumb,(x,y))
        labels.text((i*300+8,row*500+470),theme+" / "+aspect,fill="white")
theme_sheet.save(out/"theme-contact-sheet.png")
