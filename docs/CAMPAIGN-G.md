# Campaign G — R7 contract and evidence ledger
Baseline: ad9dd81dede7adb4a8883ec18b5c99ba0a268bc3; A–F CI 47082819328 green. No merge or tag implied.
Source: original AetherAtlas Master Implementation Handoff, G1–G5. All five are hard requirements. Local offline runtime, CPU, strict provenance, bounded input and A–F compatibility remain hard constraints. Only local source packs may be prepared; no background downloader.
| ID | Contract | Acceptance evidence | State |
|---|---|---|---|
| G1 | Pinned 50m/10m data packs, prepare/verify/import, viewpoint, TopoJSON | Actual pinned pack, locked offline render, reversed/shared arcs and holes, tamper | OPEN |
| G2 | Spatial index, resolution-aware LOD, shared coverage generalization, no lost islands/holes | Source equality, coverage and Hausdorff tests, topology fixtures, measured time/RAM | OPEN |
| G3 | Regional Albers/Lambert, Robinson, orthographic, allowlisted parameters, distortion/north/scale | Reference/roundtrip/horizon/invalid-parameter tests and render | OPEN |
| G4 | Licensed local DEM, georeferencing, hillshade, ramps, contours, bathymetry | Analytic plane, mask, geotransform, contour, tiled reprojection and provenance tests | OPEN |
| G5 | Multipage A4/A3 PDF/SVG, scale, insets, index, coordinates, bleed, source appendix | Actual render/page inspection, scale reference, vector checks and deterministic layout | OPEN |

Plan: B1 ingestion and core acceleration; B2 projection catalog; B3 DEM and print; B4 integration/falsification and packaging. Maintain exact default rendering; explicit LOD cannot change source geometry. Assume single local workspace and explicit user-provided licensed data; any unsupported geometry/CRS is rejected with a diagnostic. No external service, enterprise auth, Kubernetes or deployment applicable to local application. External reviewers: relevant Trillion Developer++ and Algorithm Foundry guidance; no claim of separate autonomous agent execution. R7 verdict remains conditional until actual evidence.

## Falsification log
- G1 scoped run 47086947278: actual coastline byte pin mismatch. Upstream tree re-read showed one omitted hex digit; regenerate all catalog entries directly from exact tree records. Do not waive hash.
- G3 scoped run 47087375099: 41 passed, two failed (Robinson envelope recursion at tabulated coefficient knots; orthographic projected boundary chord intersections). Use monotone Robinson envelope, with padding; refine orthographic polygon tessellation until valid, or fail explicitly. Local diagnostic of the pinned basemap isolated land-0095, land-0110, land-0112 and land-0124. Refined 4 m or better samples resolved the observed cases without area repair. Exact-head tests required.

## G4–G5 implemented surfaces (awaiting CI)
- terrain.py: local TIFF only, optional Rasterio 1.4.3, explicit license/locator/datum, vertical unit and depth sign, tiled NaN normalization, nearest/bilinear reprojection, projected-grid Lambertian hillshade, transparent NoData, marching-squares GeoJSON contour fragments. Synthetic evidence is expressly not real terrain.
- print_atlas.py: optional pypdf 5.9.0, Skia vector PDF, A4/A3 portrait or landscape, actual-size points, bleed/trim boxes, independent inset extent and local geodesic scale, SVG pages, map index and wrapped provenance appendix. Independent PDFium actual-page raster evidence required. No font files emitted separately.
- CLI: pack, data topojson, explicit --lod-pixels, terrain, print. No new cloud service.

- G4 scoped 47088287313 green; actual pinned 50m coastline pack and analytic/mask/depth tests pass on Ubuntu. G5 scoped 47088824385: 46 passed, two failed exact MediaBox checks: Skia emits integer-point media boxes (612 vs 612.2834646; 1208 vs 1207.5590551). Restore exact PDF media/crop/trim/bleed boxes and translate top-origin layout by fractional height delta. Keep original 0.01 pt tolerances. Also align actual vector embedding scale precision with reported local scale and paginate map index. New independent densified Hausdorff and T-junction/corridor checks added.

- Scoped 47089221320: **51 passed**. Exact A4/A3 PDF sizes and deterministic repeat hashes passed. Both actual four-page PDF atlases produced and independently rasterized; zero PDF raster image objects on both. Terrain and coastline artifacts produced. Evidence script failed at final import `from tools.release_evidence` (when invoked as a script); corrected to sibling module import. Final full A–F+G matrix includes optional wheels, offline installed CLI, catalog acquisition/verification, independent PDFium rendering, original regressions and parity. Earlier tests do not certify new head.

- Full catalog run 47089957075 exposed four upstream defects, not checksum failures: 10m countries ring self-intersection [35.621087,23.139293], 10m lakes ring self-intersection [-101.775657,58.608011], empty coordinate arrays in both river resolutions. Narrow normalization for these authenticated catalog records only: area-preserving polygon repair with before/after hashes, and omission of zero-position river records with source indices. Keep complete original bytes and properties in raw pack; replay and validate the normalization ledger at verify. Ordinary import remains strict. Real catalog rerun required; material area changes still fail. No source fingerprint relaxed.
