# A0 source and capability audit

Read-only archive: https://github.com/SaridakisStamatisChristos/Aethercreativefactory

| Commit | Source | Exact blob | Decision |
|---|---|---|---|
| aa37cd94abebb95d02109b6d1c94250d90566dc9 | source/core/docuframe/maps.py | f208a17180eb98d6a368eeefac2ffd9517a0dd02 | rejected: lost holes, remote cache fill, vertex clipping, name keys |
| aa37cd94abebb95d02109b6d1c94250d90566dc9 | source/core/docuframe/render.py | 64efb394bab37e6bf6a1e763e85a2b759cc32018 | reference only: frame pipes, chunking, process cleanup |
| aa37cd94abebb95d02109b6d1c94250d90566dc9 | source/skills/docuframe/styles/vintage-atlas/style.json | ad05b241c6be70f69f59dce9438842625fe1d253 | palette adapted in aetheratlas/render.py |
| d0d690c38562ec500b6b7f0eadf406c25ad0db8d | source/skills/cinematic-film/scripts/make_map.py | 37018d6be0ac7f8c3e20e3c5f384fc51ad851775 | reference only; rejected ring clipping, name-keyed regions and opposite coordinate order |

Both original MIT licenses retained under licenses/. No upstream scripts executed; no upstream runtime dependency. Native geometry uses GEOS/PROJ; Skia CPU rasterizes an SVG display list; Noto fonts are outlined through fontTools so glyph paths are shared. Original procedural Atlas themes and camera design. Pinned Natural Earth land and Noto font assets separately verified blob-identical to their source commits.

A0 capability probe: https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47065786693
- Windows and Ubuntu CPython 3.11 wheel installs and probe passed after adding Linux EGL/GL shared libraries.
- Linux artifact 15698008717 downloaded and plate-1280-2.png visually inspected: correct rectangular hole, route stroke, label visible. This is a synthetic rendering capability probe, not cartographic evidence.
- Initial invalid YAML and Linux missing-library failures preserved in verification ledger.
- Full production renderer geographic and visual gates separate; no claim that upstream geographic code is verified.
