"""Reproducible editable example workspaces. No fabricated historical geography."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .project import ASSETS, Project, atomic_write, canonical, check_assets, fail, file_sha

EXAMPLES={
    "mediterranean-passages":("Mediterranean passages","vintage-atlas",20,False),
    "historical-snapshots":("A fictional polity across eras","ink-engraved",30,False),
    "trade-network":("Illustrative exchange network","cinematic-dark",20,True),
    "data-atlas":("A study in quantities","modern-analytical",10,False),
    "archival-dossier":("Athens and the modern Olympic revival","editorial-dossier",20,False),
    "world-seam-and-holes":("World seams and interior rings","modern-analytical",5,False),
}
NE={"id":"natural-earth","title":"Natural Earth 1:110m land · v5.1.2","rights":"public domain",
    "locator":"https://github.com/nvkelso/natural-earth-vector/blob/f1890d9f152c896d250a77557a5751a93d494776/geojson/ne_110m_land.geojson",
    "author":"Natural Earth","notes":"Modern physical land; not historical or political boundaries."}
PLACES={"id":"places","title":"Natural Earth populated places · v5.1.2","rights":"public domain",
        "locator":"https://github.com/nvkelso/natural-earth-vector/blob/f1890d9f152c896d250a77557a5751a93d494776/geojson/ne_110m_populated_places.geojson",
        "author":"Natural Earth","notes":"Coordinates extracted from source blob 7e6a4ef960d752f810a1365b73d4283b8eb6f0b9; modern geographic reference."}
DEMO={"id":"illustration","title":"Original Atlas illustration · NOT historical evidence","rights":"original example",
      "locator":"README.md","notes":"All routes, quantities, polity names and boundaries in this illustrative layer are fictional."}
IOC={"id":"ioc-history","title":"International Olympic Committee · History of the IOC","rights":"citation only; original factual summary",
     "locator":"https://www.olympics.com/ioc/history","author":"International Olympic Committee","accessed":"2026-12-03",
     "notes":"IOC foundation in 1894 and first modern Games in Athens in 1896; no archival image or text reproduced."}
IOC_2004={"id":"ioc-return","title":"IOC · Athens 1896: the renewal of an ancient tradition",
          "rights":"citation only; original factual summary",
          "locator":"https://www.olympics.com/ioc/news/athens-1896-the-renewal-of-an-ancient-tradition",
          "author":"International Olympic Committee","accessed":"2026-12-03",
          "notes":"Athens hosted the modern Olympic Games in 1896 and again in 2004."}
CITIES=[{"id":"athens","coordinates":[23.731375,37.985272],"label":"Athens / Αθήνα","priority":10},
        {"id":"rome","coordinates":[12.481313,41.897902],"label":"Rome","priority":8},
        {"id":"tunis","coordinates":[10.179678,36.802778],"label":"Tunis","priority":8},
        {"id":"istanbul","coordinates":[28.974277,41.017602],"label":"Istanbul","priority":8},
        {"id":"cairo","coordinates":[31.248022,30.051906],"label":"Cairo","priority":8}]


def feature(fid,coords):
    return {"type":"Feature","id":fid,"properties":{"name":fid},"geometry":{"type":"Polygon","coordinates":coords}}


def create_example(root,template="mediterranean-passages",*,seconds=None):
    if template not in EXAMPLES:
        fail(f"unknown example {template}")
    root=Path(root)
    if root.exists():
        fail("new refuses to overwrite an existing workspace")
    check_assets()
    root.mkdir(parents=True)
    (root/"datasets").mkdir()
    shutil.copyfile(ASSETS/"land.geojson",root/"datasets/land.geojson")
    title,theme,duration,portrait=EXAMPLES[template]
    if seconds is not None:
        duration=seconds
    fps=24
    frames=duration*fps
    settings={"width":1080 if portrait else 1920,"height":1920 if portrait else 1080,"fps":fps,"frames":frames,"theme":theme,"seed":42}
    base={"id":"base","path":"datasets/land.geojson","sha256":file_sha(root/"datasets/land.geojson"),"source_ids":["natural-earth"],"role":"modern-basemap"}
    datasets=[base]
    layers=[{"id":"land","type":"geometry","dataset":"base","role":"modern-basemap"}]
    map_spec={"extent":[-6,28,40,47],"projection":"equirectangular","central_meridian":0}
    tracks=[]
    events=[]
    extra_sources=[]
    snapshot_fade_frames=0
    overlays=[{"id":"caption","type":"caption","text":"Modern geography • illustrative narrative, not a reconstruction","start_frame":0,"end_frame":frames}]
    if template=="archival-dossier":
        map_spec={"extent":[12,30,34,46],"projection":"equirectangular","central_meridian":0}
        extra_sources=[IOC,IOC_2004]
        events=[
            {"id":"foundation","year":1894,"title":"The IOC is founded","status":"documented","source_ids":["ioc-history"]},
            {"id":"first-games","year":1896,"title":"First modern Olympic Games in Athens","status":"documented",
             "source_ids":["ioc-history","places"],"coordinates":CITIES[0]["coordinates"],
             "notes":"Modern city location; no historical site boundaries reconstructed."},
            {"id":"return","year":2004,"title":"Olympic Games return to Athens","status":"documented",
             "source_ids":["ioc-return","places"],"coordinates":CITIES[0]["coordinates"]}]
        tracks.append({"target":"history.year","keys":[{"frame":0,"value":1894.,"easing":"step"},
                      {"frame":frames//3,"value":1896.,"easing":"step"},{"frame":2*frames//3,"value":2004.,"easing":"step"}]})
        overlays=[{"id":"caption","type":"caption","text":"Modern physical geography · historical events cited to IOC","start_frame":0,"end_frame":frames,
                   "source_ids":["ioc-history","ioc-return"]},
                  {"id":"source-note","type":"source-card","text":"IOC founded 1894; Athens Games in 1896 and 2004.",
                   "start_frame":0,"end_frame":frames,"source_ids":["ioc-history","ioc-return"]}]
    elif template in ("mediterranean-passages","trade-network"):
        layers.append({"id":"cities","type":"points","status":"documented","source_ids":["places"],"points":CITIES})
        route=[CITIES[i]["coordinates"] for i in (1,2,0,3)]
        layers.append({"id":"journey","type":"route","route":route,"source_ids":["illustration"],"status":"illustrative",
                       "label":"Authored connections","mode":"geodesic"})
        tracks.append({"target":"journey.progress","keys":[{"frame":0,"value":0.0},{"frame":frames-1,"value":1.0,"easing":"smoothstep"}]})
        if template=="trade-network":
            markers=[dict(c,value=v) for c,v in zip(CITIES,[12,25,5,0,9])]
            layers.append({"id":"exchange","type":"symbols","points":markers,"source_ids":["illustration"],"unit":"fictional units","max_value":25.0})
    else:
        if template=="world-seam-and-holes":
            map_spec={"extent":[-180,-75,180,85],"projection":"equal-earth","central_meridian":0}
            a=feature("seam-ring",[[[170,-25],[-170,-25],[-170,-10],[170,-10],[170,-25]],[[175,-21],[175,-15],[-175,-15],[-175,-21],[175,-21]]])
            b=feature("interior-ring",[[[-40,0],[-10,0],[-10,25],[-40,25],[-40,0]],[[-33,7],[-33,18],[-18,18],[-18,7],[-33,7]]])
        else:
            a=feature("fiction-west",[[[8,35],[15,35],[15,41],[8,41],[8,35]]])
            b=feature("fiction-east",[[[19,35],[26,35],[26,41],[19,41],[19,35]]])
        geo={"type":"FeatureCollection","features":[a,b]}
        atomic_write(root/"datasets/illustrative.geojson",canonical(geo))
        datasets.append({"id":"fixture","path":"datasets/illustrative.geojson","sha256":file_sha(root/"datasets/illustrative.geojson"),
                         "role":"illustrative","source_ids":["illustration"]})
        if template=="historical-snapshots":
            versions=[{"entity_id":"fictional-polity","version_id":"early","dataset":"fixture","feature_id":"fiction-west",
                       "valid_from":-10,"valid_to":1,"status":"illustrative","source_ids":["illustration"]},
                      {"entity_id":"fictional-polity","version_id":"late","dataset":"fixture","feature_id":"fiction-east",
                       "valid_from":2,"valid_to":10,"status":"illustrative","source_ids":["illustration"]}]
            layers.append({"id":"polity","type":"territory","versions":versions})
            snapshot_fade_frames=min(fps,max(1,frames//6))
            tracks.append({"target":"history.year","keys":[{"frame":0,"value":-1.0,"easing":"step"},
                                                            {"frame":frames//3,"value":1.0,"easing":"step"},
                                                            {"frame":2*frames//3,"value":2.0,"easing":"step"}]})
        elif template=="data-atlas":
            layers.append({"id":"quantity","type":"choropleth","dataset":"fixture","label":"Synthetic quantity","unit":"fictional units",
                           "source_ids":["illustration"],"bins":[0.,10.,20.],"values":[{"feature_id":"fiction-west","value":0.},
                                                                                      {"feature_id":"fiction-east","value":None}]})
        else:
            layers.append({"id":"seam-test","type":"geometry","dataset":"fixture","role":"illustrative","source_ids":["illustration"]})
    if template not in ("world-seam-and-holes","data-atlas"):
        first,last=(1.18,1.0) if template=="archival-dossier" else (1.0,1.18)
        tracks.append({"target":"camera.zoom","keys":[{"frame":0,"value":first},{"frame":frames-1,"value":last,"easing":"smoothstep"}]})
    scene={"id":"opening","start_frame":0,"end_frame":frames,"map":map_spec,"layers":layers,"tracks":tracks,"overlays":overlays,
           "events":events,"snapshot_fade_frames":snapshot_fade_frames}
    project=Project.model_validate({"id":template,"title":title,"settings":settings,"sources":[NE,PLACES,DEMO]+extra_sources,"datasets":datasets,"scenes":[scene]})
    atomic_write(root/"project.json",canonical(project))
    notes=f"# {title}\n\nModern land and city coordinates from pinned Natural Earth v5.1.2. All authored routes, quantities and fictional territories are illustrative and must not be presented as historical evidence. See project sources and dataset checksums.\n"
    if template=="archival-dossier":
        notes+="\nHistorical timeline: IOC founded in 1894, first modern Olympic Games in Athens in 1896, Games return to Athens in 2004. Original factual summaries from the linked IOC sources; modern land is not a reconstruction.\n"
    (root/"README.md").write_text(notes,encoding="utf-8")
    return root
