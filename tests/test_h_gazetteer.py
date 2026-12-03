import pytest
from aetheratlas.gazetteer import Place,Gazetteer,Search,fold
from aetheratlas.chronology import DateRange,nominal_date
from aetheratlas.project import AtlasError

def p(id,name,coords,start=None,end=None):
    temporal={"kind":"unknown"} if start is None else {"kind":"span","start":{"earliest":{"year":start,"original":str(start)}},"end":{"earliest":{"year":end,"original":str(end)}}}
    return Place.model_validate({"id":id,"label":name,"coordinates":coords,"source_ids":["source"],
        "aliases":[{"id":"local","name":name,"language":"el","temporal":temporal,"source_ids":["source"]}]})

def test_accent_duplicate_names_temporal_and_confirmation():
    g=Gazetteer([p("athens","Αθήνα",[23.7,38.],1800,2100),p("other","Αθηνα",[25.,40.],1900,2100),p("unknown","Αθήνα",None)])
    q=Search(name="ΑΘΗΝΑ",language="el",date=DateRange(earliest=nominal_date(1896)))
    result=g.search(q)
    assert {x["place_id"] for x in result["candidates"]}=={"athens","unknown"}
    assert result["ambiguous"] and result["resolution"]=="unresolved"
    assert {x["date_match"] for x in result["candidates"]}=={"definite","unknown"}
    row=g.confirm(q,"athens","local",result["candidate_sha256"],"Checked source and location","r1")
    assert row.place_id=="athens" and len(row.candidates)==2
    with pytest.raises(AtlasError):
        g.confirm(q,"other","local",result["candidate_sha256"],"guess","r2")
    with pytest.raises(AtlasError):
        g.confirm(q,"athens","local","0"*64,"stale","r2")
    assert fold("Μάϊος")==fold("ΜΑΙΟΣ")

def test_spatial_cross_seam_and_missing_location():
    g=Gazetteer([p("east","Test",[179.,2.]),p("west","Test",[-179.,2.]),p("seam","Test",[180.,2.]),p("outside","Test",[0.,2.]),p("unknown","Test",None)])
    assert g.spatial([170.,0.,-170.,5.])=={"east","west","seam"}
    assert g.spatial([-180.,0.,-170.,5.])=={"west","seam"}
    res=g.search({"name":"test","bounds":[170.,0.,-170.,5.]})
    assert {x["place_id"] for x in res["candidates"]}=={"east","west","seam","unknown"}
