import pytest
from aetheratlas.print_atlas import PrintPlan,Plate,export,PT
from aetheratlas.demo import create_example
from aetheratlas.project import AtlasError,file_sha

@pytest.mark.parametrize("size,orientation,expected",[("A4","portrait",(210,297)),("A3","landscape",(420,297))])
def test_print_physical_pages_and_inset(tmp_path,size,orientation,expected):
    pypdf=pytest.importorskip("pypdf")
    root=create_example(tmp_path/"atlas",seconds=1)
    plan=PrintPlan(size=size,orientation=orientation,plates=[
        Plate(frame=0,title="Mediterranean",inset_extent=[20.,34.,27.,41.]),
        Plate(frame=12,title="Route detail")])
    folder=tmp_path/"print"
    info=export(root,folder,plan)
    r=pypdf.PdfReader(folder/"atlas.pdf")
    assert len(r.pages)==info["page_count"]==4
    for p in r.pages:
        assert float(p.trimbox.width)==pytest.approx(expected[0]*PT,abs=.01)
        assert float(p.trimbox.height)==pytest.approx(expected[1]*PT,abs=.01)
        assert float(p.mediabox.width)==pytest.approx((expected[0]+6)*PT,abs=.01)
        assert float(p.bleedbox.width)==pytest.approx(float(p.mediabox.width),abs=.01)
    assert [p["kind"] for p in info["pages"]]==["index","map","map","sources"]
    page=info["pages"][1];a=page["local_scale"];b=page["inset"]["scale"]
    assert a["ratio"]!=b["ratio"]
    assert a["ratio"]==pytest.approx(a["ground_metres"]/(a["bar_mm"]/1000))
    assert "natural-earth" in info["pages"][-1]["source_ids"]
    assert b"pt\"" in (folder/"page-002.svg").read_bytes()
    assert info["pdf_sha256"]==file_sha(folder/"atlas.pdf")
    second=export(root,tmp_path/"repeat",plan)
    assert second["pdf_sha256"]==info["pdf_sha256"]
    assert [p["sha256"] for p in second["pages"]]==[p["sha256"] for p in info["pages"]]
    with pytest.raises(AtlasError,match="exists"):
        export(root,folder,plan)
