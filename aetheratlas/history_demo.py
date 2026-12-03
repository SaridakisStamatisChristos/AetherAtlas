"""Original, citation-only curated Athens 1896 evidence dataset.

No historical boundary or archival image is copied. The modern location
anchor is from the already pinned Natural Earth v5.1.2 place record.
"""
from .demo import PLACES,CITIES,create_example
from .history_store import LabStore
from .evidence import Lab

IOC={
    "id":"ioc-1896","title":"IOC — Athens 1896: The revival of the Olympic Games",
    "author":"International Olympic Committee","rights":"citation only; original factual summary",
    "locator":"https://www.olympics.com/ioc/news/athens-1896-the-revival-of-the-olympic-games",
    "accessed":"2026-12-03","notes":"Article reports 241 entrants from 14 nations and 43 events. No image or article text reproduced."}
OPENING={
    "id":"ioc-opening","title":"IOC — 6 April 1896: the 100m opens the first Olympic Games of the modern era",
    "author":"International Olympic Committee","rights":"citation only; original factual summary",
    "locator":"https://www.olympics.com/ioc/news/6-april-1896-the-100m-opens-the-first-olympic-games-of-the-modern-era?esi=true",
    "accessed":"2026-12-03","notes":"Opening ceremony at the Panathenaic Stadium on 6 April 1896."}
OLY={
    "id":"olympedia-1896","title":"Olympedia — 1896 Summer Olympics, edition 1",
    "author":"Olympedia / OlyMADMen","rights":"citation only; original factual summary",
    "locator":"https://www.olympedia.org/editions/1",
    "accessed":"2026-12-03","notes":"Facts table reports 176 participants from 13 countries; overview states 25 March Julian = 6 April Gregorian. Reporting definitions may differ; no adjudication."}
CURATION={
    "id":"curation","title":"AetherAtlas original evidence curation, version 1",
    "author":"AetherAtlas","rights":"original factual annotations; no third-party media included",
    "locator":"aetheratlas/history_demo.py","published":"2026-12-03",
    "notes":"Coverage statements and explicit uncertainty authored for this small teaching dataset, not historical claims."}

def date(y,m,d,calendar,original):
    return {"year":y,"month":m,"day":d,"calendar":calendar,"original":original}

def occurrence(d):
    return {"kind":"occurrence","start":{"earliest":d}}

def period():
    return {"kind":"span","start":{"earliest":date(1896,4,6,"gregorian","6 April 1896 (Gregorian)")},
            "end":{"earliest":date(1896,4,16,"gregorian","Exclusive day after 15 April 1896")},
            "original":"6–15 April 1896 inclusive; derived exclusive end for the query model"}

def demo_query():
    return {"date":{"earliest":date(1896,4,6,"gregorian","6 April 1896"),
                    "latest":date(1896,4,15,"gregorian","15 April 1896")},
            "bounds":[21.5,36.8,25.5,39.4]}

def demo_lab():
    g=occurrence(date(1896,4,6,"gregorian","6 April 1896"))
    j=occurrence(date(1896,3,25,"julian","25 March 1896 (Julian)"))
    return Lab.model_validate({
        "id":"athens-1896-v1","title":"Athens 1896 | evidence and interpretation",
        "coverage_note":"Small, citation-only period study. Athens is a modern city reference point, not the reconstructed stadium or city limits. Venue footprint, historical routes and wider geographic coverage are unknown. Participation totals are competing source reports, not resolved facts.",
        "sources":[IOC,OPENING,OLY,PLACES,CURATION],
        "places":[{"id":"athens","label":"Athens / Αθήνα","coordinates":CITIES[0]["coordinates"],
            "location_note":"Modern Natural Earth city anchor; not a precise 1896 location.",
            "source_ids":["places"],"aliases":[
                {"id":"en","name":"Athens","language":"en","source_ids":["places","ioc-opening"]},
                {"id":"el","name":"Αθήνα","language":"el","source_ids":["places"],"temporal":{"kind":"unknown","original":"Historical validity not established by modern gazetteer"}},
                {"id":"romanized","name":"Athina","language":"und","source_ids":["olympedia-1896"]}]}],
        "nodes":[
            {"id":"games","kind":"event","title":"First modern Olympic Games","temporal":period(),"place_ids":["athens"],"source_ids":["ioc-1896","olympedia-1896"],"status":"documented"},
            {"id":"opening","kind":"event","title":"Opening ceremony","temporal":g,"place_ids":["athens"],"source_ids":["ioc-opening","olympedia-1896"],"status":"documented"},
            {"id":"king","kind":"person","title":"King George I","source_ids":["olympedia-1896"],"status":"documented"},
            {"id":"organizers","kind":"group","title":"Organizing Committee for the Games","source_ids":["olympedia-1896"],"status":"documented"},
            {"id":"venue-footprint","kind":"region-version","title":"Panathenaic Stadium footprint — not reconstructed","source_ids":["ioc-opening","curation"],"temporal":g,"status":"unknown",
             "notes":"The venue name is sourced; no period geometry is provided. Do not substitute modern polygon."}],
        "views":[{"id":"ioc","title":"IOC account","notes":"Official modern Olympic historical summaries."},
                 {"id":"olympedia","title":"Olympedia account","notes":"Independent historical results compilation; no forced reconciliation."}],
        "assertions":[
            {"id":"ioc-date","view_id":"ioc","subject":"opening","relation":"reported-opening-date","literal":"6 April 1896 (Gregorian)","temporal":g,"source_ids":["ioc-opening"],"status":"documented"},
            {"id":"ioc-count","view_id":"ioc","subject":"games","relation":"reported-participation","literal":"241 entrants / 14 nations","temporal":period(),"source_ids":["ioc-1896"],"status":"disputed","dispute_group":"participation","notes":"Reported by source; counting conventions not reconciled."},
            {"id":"ioc-venue","view_id":"ioc","subject":"opening","relation":"venue","object_id":"venue-footprint","temporal":g,"source_ids":["ioc-opening"],"status":"documented"},
            {"id":"oly-date","view_id":"olympedia","subject":"opening","relation":"reported-opening-date","literal":"25 March 1896 (Julian) = 6 April (Gregorian)","temporal":j,"source_ids":["olympedia-1896"],"status":"documented"},
            {"id":"oly-count","view_id":"olympedia","subject":"games","relation":"reported-participation","literal":"176 participants / 13 countries","temporal":period(),"source_ids":["olympedia-1896"],"status":"disputed","dispute_group":"participation","notes":"Reported by source; counting conventions not reconciled."},
            {"id":"oly-host","view_id":"olympedia","subject":"games","relation":"host-city","object_id":"athens","temporal":period(),"source_ids":["olympedia-1896"],"status":"documented"},
            {"id":"oly-opened","view_id":"olympedia","subject":"opening","relation":"officially-opened-by","object_id":"king","temporal":j,"source_ids":["olympedia-1896"],"status":"documented"},
            {"id":"oly-organized","view_id":"olympedia","subject":"games","relation":"organizing-committee","object_id":"organizers","temporal":period(),"source_ids":["olympedia-1896"],"status":"documented"}]})

def create_history_demo(workspace):
    root=create_example(workspace,"archival-dossier")
    return LabStore(root).init(demo_lab())
