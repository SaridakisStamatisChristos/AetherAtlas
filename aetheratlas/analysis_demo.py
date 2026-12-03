"""Synthetic quantitative examples; no real trade, population or migration inferred."""
from .demo import create_example
from .quantitative import AnalysisStore,Quantitative

def box(id,x,y,w,h):
    return {"id":id,"geometry":{"type":"Polygon","coordinates":[[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]]]},"source_ids":["synthetic"]}
def demo():
    regions=[box("west",0.,0.,100000.,100000.),box("east",100000.,0.,100000.,100000.),box("north",0.,100000.,200000.,100000.)]
    observations=[]
    for year,vals in [(2000,[(12,1200),(8,1600),(0,1000)]),(2005,[(20,1250),(None,1700),(15,1100)]),(2010,[(25,1300),(32,1800),(20,1200)])]:
        for id,(num,den) in zip(("west","east","north"),vals):
            observations.append({"region":id,"time":year,"numerator":num,"denominator":den,"source_ids":["synthetic"]})
    nodes=[{"id":id,"label":id.title(),"xy":xy,"source_ids":["synthetic"]} for id,xy in [("west",[50000.,50000.]),("east",[150000.,50000.]),("north",[100000.,150000.])]]
    edges=[]
    for t,weights in [(2000,[12,4,8]),(2005,[25,10,None]),(2010,[18,12,16])]:
        for id,a,b,w in zip(("west-east","west-east-2","north-west"),("west","west","north"),("east","east","west"),weights):
            edges.append({"id":id,"origin":a,"destination":b,"time":t,"weight":w,"source_ids":["synthetic"]})
    return Quantitative.model_validate({"title":"Synthetic regional indicators","qualification":"Illustrative equal-area regions, fictional counts and flows; NOT observed population, trade or historical geography.",
        "sources":[{"id":"synthetic","title":"Original synthetic quantitative fixture","rights":"Original example","locator":"aetheratlas/analysis_demo.py"}],
        "extent":[0.,0.,200000.,200000.],"regions":{"crs":"EPSG:6933","features":regions},
        "thematic":{"unit":"cases / 1,000 people","numerator_unit":"cases","denominator_unit":"people","mode":"rate","scale":1000.,"classification":"manual","bins":[0.,5.,10.,15.,20.],"observations":observations},
        "vector_left":{"crs":"EPSG:6933","features":regions},
        "vector_right":{"crs":"EPSG:6933","features":[box("overlay",50000.,50000.,100000.,100000.)]},"predicate":"intersection",
        "flow":{"purpose":"civilian-trade","unit":"fictional units","nodes":nodes,"edges":edges},
        "density_grid":{"bounds":[0.,0.,200000.,200000.],"nx":24,"ny":24,"bandwidth_m":20000.,"edge_policy":"renormalize","weight_unit":"fictional mass","points":[{"id":"p1","xy":[50000.,50000.],"weight":10.,"source_ids":["synthetic"]},{"id":"p2","xy":[150000.,150000.],"weight":20.,"source_ids":["synthetic"]}]}})

def create_analysis_demo(workspace):
    root=create_example(workspace,"data-atlas")
    return AnalysisStore(root).save(demo())
