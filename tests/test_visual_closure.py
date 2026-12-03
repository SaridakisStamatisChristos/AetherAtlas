import pytest
from aetheratlas.scene import Atlas
from aetheratlas.demo import create_example
from aetheratlas.render import THEMES,render_frame,font_supported
from aetheratlas.timeline import split_project

def luminance(color):
    c=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),c))

@pytest.mark.parametrize("name",list(THEMES))
def test_text_theme_contrast(name):
    t=THEMES[name]
    a,b=sorted((luminance(t.paper),luminance(t.ink)))
    assert (b+.05)/(a+.05)>=4.5
    assert font_supported("Approx. 35 km / Αθήνα",t.font)

def test_dossier_source_card_motion_and_split(tmp_path):
    root=create_example(tmp_path/"dossier","archival-dossier",seconds=3)
    a=Atlas(root)
    first,rest=a.compile(0,"draft"),a.compile(12,"draft")
    assert 0<first.metadata["source_card"]["phase"]<1
    assert rest.metadata["source_card"]["phase"]==1
    assert b"EDITORIAL SOURCE NOTE" in rest.display.svg()
    assert b"ioc-history" in rest.display.svg()
    assert render_frame(rest.display).startswith(b"\x89PNG")
    b=Atlas(root,split_project(a.project,"opening",6,"second"))
    for frame in (6,10,12,24):
        assert a.compile(frame,"draft").metadata["source_card"]==b.compile(frame,"draft").metadata["source_card"]

def test_independent_claim_styles(tmp_path):
    root=create_example(tmp_path/"claim","historical-snapshots",seconds=3)
    a=Atlas(root)
    raw=a.project.model_dump(mode="json")
    layer=raw["scenes"][0]["layers"][1]
    layer["type"]="claim"
    v=layer["versions"][0]
    v["claim_group"]="first"
    layer["versions"].append(dict(v,entity_id="other-polity",version_id="other",claim_group="second"))
    b=Atlas(root,raw)
    f=b.compile(0,"draft")
    legend=f.metadata["claim_legend"]
    assert {v["group"] for v in legend}=={"first","second"}
    assert len({(v["fill"],v["slope"],v["spacing"]) for v in legend})==2
    assert len(f.metadata["selected_versions"])==2
