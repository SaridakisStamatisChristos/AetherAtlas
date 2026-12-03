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
