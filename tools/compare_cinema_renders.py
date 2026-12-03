"""Cross-platform actual cinematic plate parity; compare alpha as well as color."""
from pathlib import Path
import json,sys
import numpy as np
from PIL import Image

names=["cinema-"+x+".png" for x in ("globe","globe-end","relief","archive","plate")]+["portrait-"+x+".png" for x in ("document-stack","engraved-route","photo-frame","timeline")]
a,b=map(Path,sys.argv[1:3])
rows=[]
for name in names:
    left,right=(np.asarray(Image.open(root/name).convert("RGBA"),dtype=np.int16) for root in (a,b))
    expected=(960,540,4) if name.startswith("portrait-") else (540,960,4)
    assert left.shape==right.shape==expected,(name,left.shape,right.shape)
    d=np.abs(left-right)
    row={"file":name,"fraction_within_16":float(np.mean(np.max(d,axis=2)<=16)),"mean_absolute_error":float(d.mean())}
    assert row["fraction_within_16"]>=.97 and row["mean_absolute_error"]<=2,row
    rows.append(row)
Path("cinema-render-parity.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")
print(json.dumps(rows))
