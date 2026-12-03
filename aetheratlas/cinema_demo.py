"""Original editable cinematic examples, with no fabricated historical claims."""
from pathlib import Path
import numpy as np
from .demo import create_example,NE,PLACES,DEMO
from .cinematic import CinemaStore,Film
from .project import canonical,file_sha

TERRAIN_SOURCE={"id":"synthetic-dem","title":"Original analytic synthetic hill","rights":"Original synthetic DEM","locator":"aetheratlas/cinema_demo.py","notes":"Analytic height fixture, not an actual terrain survey."}

def create_demo(workspace,*,seconds=10,portrait=False):
    if type(seconds) is not int or not 1<=seconds<=300:raise ValueError("demo shot seconds must be 1–300")
    root=create_example(workspace,"mediterranean-passages",seconds=1)
    import rasterio
    from rasterio.transform import from_bounds
    from .terrain import prepare
    path=root/"synthetic-hill.tif"
    y,x=np.mgrid[-1:1:65j,-1:1:65j]
    heights=(1250*np.exp(-4*(x*x+y*y))+400*np.exp(-12*((x+.5)**2+(y-.45)**2))).astype(np.float32)
    bounds=[400000.,4000000.,410000.,4010000.]
    with rasterio.open(path,"w",driver="GTiff",width=65,height=65,count=1,dtype="float32",crs="EPSG:32634",transform=from_bounds(*bounds,65,65)) as ds:ds.write(heights,1)
    prepare(path,root/"terrain-demo",license=TERRAIN_SOURCE["rights"],locator=TERRAIN_SOURCE["locator"],datum="Synthetic local zero, metres",unit="m")
    path.unlink()
    n=24*seconds
    def track(lon,lat,end=None):
        keys=[{"frame":0,"longitude":lon,"latitude":lat,"zoom":1.}]
        if end is not None and n>1:keys.append({"frame":n-1,"longitude":end[0],"latitude":end[1],"zoom":1.})
        return {"keys":keys}
    # For long validation movies avoid implying any live archival narrative;
    # most shots are deliberately static and the opening rotates if requested.
    rotate=(seconds<=10)
    markers=[{"id":"athens","coordinates":[23.731375,37.985272],"label":"Athens / Αθήνα","source_ids":["places"]},
             {"id":"rome","coordinates":[12.481313,41.897902],"label":"Rome","source_ids":["places"]}]
    route={"id":"schematic","coordinates":[[-8.,38.],[23.731375,37.985272],[35.,31.]],"source_ids":["illustration"]}
    shots=[
        {"id":"earth","kind":"globe","title":"A world in motion","subtitle":"Authalic sphere · modern geographic reference","frames":n,"camera":track(-15.,20.,(34.,35.) if rotate else None),"sources":["natural-earth","places","illustration"],"markers":markers,"routes":[route]},
        {"id":"relief","kind":"relief","title":"Reading the landscape","subtitle":"Original synthetic elevation fixture · not a real survey","frames":n,"camera":track(0.,0.,(30.,0.) if rotate else None),"sources":["synthetic-dem"],"terrain":{"manifest":"terrain-demo/terrain.json","manifest_sha256":file_sha(root/"terrain-demo/terrain.json"),"epsg":32634,"bounds":bounds,"samples":49,"exaggeration":2.5,"elevation":38.,"azimuth":315.}},
        {"id":"dossier","kind":"archive","title":"An atlas of evidence","subtitle":"Original editorial document stack · no authentic archive","frames":n,"camera":track(22.,35.),"sources":["natural-earth","illustration"],"routes":[route],"overlay_motion_blur":3},
        {"id":"plate","kind":"plate","title":"From globe to map","subtitle":"Editorial cut · existing cartographic plate","frames":n,"camera":track(0.,0.),"sources":[],"plate_frame":0},
    ]
    from .scene import Atlas
    a=Atlas(root)
    sources={s["id"]:s for s in [NE,PLACES,DEMO,TERRAIN_SOURCE]}
    for id,s in a.sources.items():sources[id]=s.model_dump(mode="json")
    shots[-1]["sources"]=sorted(a.sources)
    doc={"id":"cinematic-demo","title":"The shape of geography","qualification":"Illustrative cinematic study · modern geography · synthetic relief, not historical reconstruction.",
        "settings":{"width":1080 if portrait else 1920,"height":1920 if portrait else 1080,"fps":24,"frames":n*4,"theme":"cinematic-dark"},
        "sources":list(sources.values()),"chapters":[{"id":"earth-chapter","title":"01 / Earth and relief","shots":shots[:2]},{"id":"archive-chapter","title":"02 / The visual record","shots":shots[2:]}]}
    return CinemaStore(root).save(Film.model_validate(doc))
