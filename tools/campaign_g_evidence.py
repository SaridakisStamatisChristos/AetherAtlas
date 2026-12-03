"""Real print/terrain evidence with independent PDFium rendering and LOD timings."""
from pathlib import Path
import json
import statistics
import time
import math
import numpy as np
from aetheratlas.demo import create_example
from aetheratlas.scene import Atlas
from aetheratlas.project import canonical
from aetheratlas.render import render_frame
from aetheratlas.workspace import Workspace
from aetheratlas.print_atlas import export,PrintPlan,Plate
from aetheratlas.terrain import prepare,render

out=Path("verification-g")
out.mkdir(exist_ok=True)
root=create_example(out/"workspace",seconds=2)
atlas=Atlas(root)
import pypdfium2 as pdfium
for size,orientation in (("A4","portrait"),("A3","landscape")):
    dest=out/(size+"-atlas")
    info=export(atlas,dest,PrintPlan(size=size,orientation=orientation,plates=[
        Plate(frame=0,title="Mediterranean passages",inset_extent=[20.,34.,27.,41.]),
        Plate(frame=47,title="Journey across the sea")]))
    pdf=pdfium.PdfDocument(dest/"atlas.pdf")
    assert len(pdf)==info["page_count"]
    for i in range(len(pdf)):
        page=pdf[i]
        bitmap=page.render(scale=1.5)
        im=bitmap.to_pil().convert("RGB")
        assert np.asarray(im).std()>5
        im.save(dest/f"proof-{i+1:03d}.png")
        bitmap.close();page.close()
    pdf.close()
import rasterio
from rasterio.transform import from_origin
x,y=np.meshgrid(np.linspace(-2,2,512),np.linspace(-2,2,512))
z=(1200*np.exp(-((x-1)**2+(y+.4)**2)) + 800*np.sin(1.7*x)*np.cos(1.5*y)-300).astype(np.float32)
z[100:160,100:160]=-9999
src=out/"illustrative-dem.tif"
with rasterio.open(src,"w",driver="GTiff",width=512,height=512,count=1,dtype="float32",crs="EPSG:32634",transform=from_origin(500000,4000000,30,30),nodata=-9999) as ds:
    ds.write(z,1)
terrain=out/"terrain"
prepare(src,terrain,license="Original synthetic QA fixture",locator="tools/campaign_g_evidence.py; NOT real elevation",datum="synthetic test datum")
render(terrain,out/"illustrative-terrain.png",epsg=32634,bounds=[500000,3984640,515360,4000000],width=512,height=512,levels=[-250,0,250,500,750,1000])
# Same workload, profile, source and camera; explicit 0.5-pixel approximation
# reported as separate semantics. No equivalent-quality speedup claim.
w=Workspace(root)
features=[]
for i in range(100):
    cx=-5+(i%10)*2.1;cy=32+(i//10)*1.6
    ring=[[round(cx+.55*math.cos(2*math.pi*j/1000),9),round(cy+.55*math.sin(2*math.pi*j/1000),9)] for j in range(1000)]
    ring.append(ring[0])
    features.append({"type":"Feature","id":f"cell-{i:03d}","properties":{"name":f"Cell {i:03d}"},"geometry":{"type":"Polygon","coordinates":[ring]}})
_,rev=w.snapshot()
a,rev=w.import_geojson(canonical({"type":"FeatureCollection","features":features}),"dense","illustration","illustrative",rev)
raw=a.project.model_dump(mode="json")
raw["scenes"][0]["layers"].append({"id":"dense","type":"geometry","dataset":"dense","role":"illustrative","source_ids":["illustration"]})
a,_=w.save(raw,rev)
from aetheratlas.geo import load_features
from aetheratlas.lod import generalize,lod_bucket
from shapely import get_num_coordinates
measurements={}
for profile in ("draft","hd"):
    for pixels in (0.,.5):
        a=Atlas(root)
        render_frame(a.compile(0,profile,lod_pixels=pixels).display)
        timings=[]
        for i in range(16):
            start=time.perf_counter()
            compiled=a.compile((i*3)%48,profile,lod_pixels=pixels)
            render_frame(compiled.display)
            timings.append((time.perf_counter()-start)*1000)
        rows=a.projected("dense","equirectangular",0,compiled.metadata["projection_sample_tolerance_m"])
        simplified=generalize(rows,lod_bucket(pixels,compiled.camera.scale))
        measurements[f"{profile}-{pixels}"]={"p50_ms":statistics.median(timings),"p95_ms":sorted(timings)[-1],
            "original_vertices":sum(int(get_num_coordinates(g)) for _,_,gs in rows for g in gs),
            "render_vertices":sum(int(get_num_coordinates(g)) for _,_,gs in simplified for g in gs)}
from tools.release_evidence import memory_bytes
report={"features":227,"vertices":105243,"sample_count":16,"p95_method":"nearest rank (16 samples, maximum)",
        "measurements":measurements,"peak_python_rss_bytes":memory_bytes(),"semantics":"0 exact; 0.5 pixel explicit LOD, not equal geometry"}
(out/"lod-benchmark.json").write_bytes(canonical(report))
print(json.dumps(report))
