"""Compare exact same committed inputs rendered by Linux and Windows lanes."""
from pathlib import Path
import json
import sys
import numpy as np
from PIL import Image

left,right=map(Path,sys.argv[1:3])
report=[]
for name in sorted(p.name for p in left.glob("theme-*.png") if p.name!="theme-contact-sheet.png"):
    a=np.asarray(Image.open(left/name).convert("RGB"),dtype=np.int16)
    b=np.asarray(Image.open(right/name).convert("RGB"),dtype=np.int16)
    assert a.shape==b.shape,name
    diff=np.abs(a-b)
    fraction=float(np.mean(np.max(diff,axis=2)<=16))
    mae=float(diff.mean())
    report.append({"file":name,"fraction_within_16":fraction,"mean_absolute_error":mae})
    assert fraction>=.97 and mae<=2,(name,fraction,mae)
assert len(report)==10,report
Path("platform-render-parity.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps(report))
