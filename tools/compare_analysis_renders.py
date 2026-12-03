"""Cross-platform comparison of the actual quantitative analysis plate."""
import json,sys
from pathlib import Path
import numpy as np
from PIL import Image
a,b=(np.asarray(Image.open(p).convert("RGB"),dtype=np.int16) for p in sys.argv[1:3])
assert a.shape==b.shape==(1210,1600,3),(a.shape,b.shape)
d=np.abs(a-b)
r={"file":"figure.png","fraction_within_16":float(np.mean(np.max(d,axis=2)<=16)),"mean_absolute_error":float(d.mean())}
assert r["fraction_within_16"]>=.97 and r["mean_absolute_error"]<=2,r
Path("analysis-render-parity.json").write_text(json.dumps(r,indent=2),encoding="utf-8")
print(json.dumps(r))
