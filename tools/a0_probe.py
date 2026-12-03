"""Isolated CPU Skia capability probe; no geographic claims."""
from pathlib import Path
import skia

out = Path("a0-output")
out.mkdir(exist_ok=True)
for width, height in [(640, 360), (1280, 720)]:
    k = width / 640
    for frame in (0, 1, 2):
        surface = skia.Surface(width, height)
        canvas = surface.getCanvas()
        canvas.clear(skia.Color(233, 220, 192))
        canvas.scale(k, k)
        path = skia.Path()
        path.addRect(skia.Rect.MakeLTRB(70, 95, 565, 300))
        path.addRect(skia.Rect.MakeLTRB(220, 150, 360, 250))
        path.setFillType(skia.PathFillType.kEvenOdd)
        canvas.drawPath(path, skia.Paint(Color=skia.Color(122, 100, 72), AntiAlias=True))
        canvas.drawLine(90, 275, 90 + frame * 210, 275, skia.Paint(Color=skia.Color(156, 47, 31), StrokeWidth=4, AntiAlias=True))
        font = skia.Font(skia.Typeface.MakeDefault(), 22)
        canvas.drawString("A0 / CPU map plate", 70, 65, font, skia.Paint(Color=skia.Color(59, 42, 26), AntiAlias=True))
        image = surface.makeImageSnapshot()
        pixels = image.toarray()
        assert tuple(pixels[int(200*k), int(290*k), :3]) in ((233,220,192),(192,220,233))
        assert tuple(pixels[int(120*k), int(100*k), :3]) in ((122,100,72),(72,100,122))
        image.save(str(out / f"plate-{width}-{frame}.png"), skia.kPNG)
print("A0 isolated probe completed")
