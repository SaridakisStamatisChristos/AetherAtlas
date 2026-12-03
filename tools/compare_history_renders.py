"""Compare the actual curated historical plate across target OSes."""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image

a,b=(np.asarray(Image.open(p).convert("RGB"),dtype=np.int16) for p in sys.argv[1:3])
assert a.shape==b.shape==(852,1600,3),(a.shape,b.shape)
d=np.abs(a-b)
report={"file":"comparison.png","fraction_within_16":float(np.mean(np.max(d,axis=2)<=16)),"mean_absolute_error":float(d.mean())}
assert report["fraction_within_16"]>=.97 and report["mean_absolute_error"]<=2,report
Path("history-render-parity.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps(report))
