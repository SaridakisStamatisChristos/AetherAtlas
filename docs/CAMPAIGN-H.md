# Campaign H — historical geographic evidence laboratory

Contract source: AetherAtlas Master Implementation Handoff, §11 H1–H5. Baseline main bfe7f8a4d729e6ead92981af85e2364877618bd8 (tree identical to green bdf3014; integration 47092141021). Core-code-first; CPU, offline, strict sources, existing films unchanged. R7 primary synthesis and evidence gate; architecture, algorithm and adversarial skills supplementary, not separately executed agents.

| Requirement | Implementation / acceptance | Initial state |
|---|---|---|
| H1 | Astronomical years; explicit proleptic Gregorian/Julian civil dates, precision/uncertainty envelopes; overlap quantification and unchanged year-only migration. Independent JDN references, BCE/leap/half-open tests. | OPEN |
| H2 | Stable place and alias IDs, language, date/source, Unicode search and spatial lookup; confirmation audit, no implicit merge. Duplicate-name, Greek accents, stale selection and missing geometry tests. | OPEN |
| H3 | Original local raster scans, rights attestation, normalized affine/projective fit with control/holdout residuals, pixel polygon editor with snapping, holes, overlap warnings and undo/redo; approximate export. Synthetic fit, ill-conditioned, invalid polygon, tampering tests. | OPEN |
| H4 | Typed user-authored graph; alternative views, disputes and confidence, temporal/spatial queries, provenance and missing evidence reports. No automatic truth assignment or film timeline mutation. | OPEN |
| H5 | Versioned deterministic historical pack with file hashes, rights/source audit, offline replay; small Athens 1896 sourced demo, explicit coverage gaps and alternative editorial representations. Actual rendered view, bibliography, replay and two-OS CI. | OPEN |

Design decisions: research lab is a separate version-1 JSON document in workspace/history-lab, not a change to Project schema 1. Calendar-free years form a nominal year axis; they are never implicitly Gregorian or Julian. Queries crossing incomparable axes return unknown. Explicit calendars use integer Julian day numbers; end bounds are exclusive, uncertainty endpoints are inclusive possibilities. Unknown dates remain unknown; no midpoint is factual. Date queries classify overlap, not truth. Local single-writer process and optimistic revision checks; no cross-process lock claim. Research view exports are explicit query snapshots with exact query JSON alongside, not inferred historical year-long validity. Scan fit uses a regional CRS84 coordinate plane, not an orthorectification or accuracy guarantee; held-out residuals reported separately. User-provided rights attestations do not establish legal rights independently. No unapproved merge/release. Cloud, database server, enterprise auth, GPU and distributed infrastructure are N/A for this local lab.

Batches: (1) chronology and gazetteer/evidence graph; (2) scan fitting/digitization; (3) bounded store/pack/CLI/browser and curated evidence; (4) independent tests, actual proof and final integration. All hard gates remain open until observed.

## H5 dataset audit — original Athens 1896 curation v1
- IOC: https://www.olympics.com/ioc/news/athens-1896-the-revival-of-the-olympic-games (241 entrants / 14 nations); https://www.olympics.com/ioc/news/6-april-1896-the-100m-opens-the-first-olympic-games-of-the-modern-era?esi=true (opening date and venue).
- Olympedia edition 1: https://www.olympedia.org/editions/1 (facts table 176 participants / 13 countries; overview explicitly equates 25 March Julian and 6 April Gregorian). Accessed 2026-12-03. Both source claims retained without reconciling counting conventions. No third-party images, article prose or scraped results database redistributed. Only original factual annotations with citation locators and exact lab-pack content hashes. No universal historical coverage or claimed legal-rights clearance.
- Modern Athens point uses existing Natural Earth v5.1.2 places pin and audited public-domain land pin. No historical venue or administrative boundaries asserted. Missing stadium footprint visible in coverage note and source audit; original source texts retained for date/calendar. Two authored source views with exact dates and participation assertions. Synthetic scan fixtures separate and explicitly illustrative.
- Offline replay validates every ZIP member, original scans, source and rights inventory, canonical lab and audit; no unsafe extraction. View renderer uses unchanged Atlas core, independent query snapshot workspaces, comparison SVG/PNG, exact query and bibliography, every artifact hash. A film's source project is never modified.

## Scoped implementation evidence
- 47097676866: H1/H2 initial scoped pass; H1 exhaustive small interval oracle and Python datetime reference, H2 Greek/duplicate names/temporal/spatial queries.
- 47097926106: H3 fit/held-out residual/hole/snap tests passed.
- 47098317539: graph joins and dispute fixture passed.
- 47098770995: deterministic original-scan pack and replay, path/tamper rejection, revision conflict and v1 migration tests passed.
- 47099254123: factual Athens comparison + manifest replay tests passed. 47099574085 interim failed because the browser page had not yet been committed; committed actual HTML/JS/CSS next, no test removed. Final browser exercise required.
- Strengthened query response budgets, append-only candidate snapshots with actual hash replay, cross-scan overlap QA and explicit disjoint-node rendering exclusion. New schema generation uses actual Pydantic models. All final claims await exact-head matrix.
