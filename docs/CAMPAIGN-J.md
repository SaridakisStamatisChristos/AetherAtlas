# Campaign J — cinematic production
Baseline cfd305c30339, identical tree to 158de015220a (142 tests per OS, all visual/catalog gates green).
Source: Master Handoff §11 J1–J5. R7 Commit / change-audit ledger.
- J1 HARD: CPU sphere explicitly labelled; inverse visible-hemisphere sampling of pinned CRS84 land; stable camera basis; graticule, depth-qualified markers and clipped geodesic arcs; no imaginary boundaries; measured render cost.
- J2 HARD: bounded DEM mesh, source units/datum, explicit exaggeration, depth buffer, near/far clipping, NoData holes, actual render.
- J3 HARD: frame-addressed spline/easing, deterministic endpoints and angle wrap; authored focus/cuts, no geographic morph; keep source/title stable.
- J4 HARD: original archive components (document stacks, inset, photo frame, engraved route, stamp, timeline callout), explicit illustrative status, safe-area/portrait checks. No external archive assets copied.
- J5 HARD: nested chapter/shot composition, selective rerender with content hashes, 4K CPU, chapter/poster/contact-sheet exports, exact frame/audio/resume evidence (3–5 min), alpha assets where supported.
Architecture: separate cinematic document and compiler, reuse pinned assets, validated terrain packs, display list, FFmpeg frame checks. No change to v1 project schema. No GPU requirement. CPU spherical, not ellipsoidal globe; geodesic path shown as spherical shortest arc (not navigation). Raster globe interior sampled at pixel centres; SVG explicitly contains a raster globe layer, not a fully vector map. No source geometry mutation. Terrain mesh uses projected metres, not geographic longitude degrees; visual elevation exaggeration only. Scope: local single writer; no hosted or distributed infrastructure. Every gate starts UNVERIFIED. Commit staging via guarded GitHub tree/commit/ref API, no force push; observed CI results documented separately.

## Evidence / repair ledger
- J1/J3 initial scoped 47114516120 at cbe60c6: 20 passed.
- J2 scoped 47115049360 at 2eefe3e: 22 passed.
- F-J01: 47115547262 at 20f4f50: 24 passed, 1 failed. Terrain interior PNG was exactly background colour despite SVG image data and valid depth mask. Skia SVGDOM binding did not paint inline image. Repair: explicit ordered CPU raster-plane compositing on the same canvas with preserved rectangular clipping and scale, vector batches through original SVGDOM; independent red/blue/green pixel oracle. Keep original actual globe/relief tests. No acceptance threshold reduced. Also preserve terrain output aspect when capping the raster. Reverify all J tests.
