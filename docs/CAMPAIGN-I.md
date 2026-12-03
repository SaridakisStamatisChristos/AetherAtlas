# Campaign I — quantitative geographic laboratory
Source: master handoff §11 I1–I5. Baseline fe663d7 (same tree as verified 92223b0, run 47101658192, 131 tests per OS). R7 contract; core-first, local CPU, no external services or mandatory GPU. Preserve A–H and the v1 project schema. No automatic navigation, historical inference or SOTA claims.

| Gate | Implementation / falsifier |
|---|---|
| I1 | Vector measures and joins; CRS84 WGS84 geodesic area and length, explicitly declared EPSG:6933 equal-area projected plane for topology, metric planar distance (not geodesic); strict mismatch rejection, hole/tangent/boundary/multiplicity tests. |
| I2 | Typed time-sliced measures, optional explicit denominator and scale, zero/missing distinction, globally fixed manual/equal/quantile classes (ties never split), uncertainty intervals, accessible palettes; independent known values and outliers. |
| I3 | Civilian directed OD network, parallel edges, self-loops, stable IDs, zero/missing distinction, optional declared node balance, deterministic circular layout and geographic abstract connections, linear width; tests for conservation and multiplicity. |
| I4 | EPSG:6933 equal-area Gaussian density with analytic cell probability (separable erf), explicit truncation or in-domain renormalization, mass accounting and units; analytic symmetry, edge, resolution and zero-input tests. |
| I5 | One validated analysis document, one query shared by report, table, charts and map; source/units and exact transforms, fixed scale across slices, synchronized browser selection/time, CSV and actual SVG/PNG proof, offline CLI/export, two-OS regression. |

Design decisions: restrict spatial overlay/nearest to declared EPSG:6933 plane; no silent projection or planar distances described as ellipsoidal. Inputs and outputs are not survey-grade; no topology implied from geodesic edges. WGS84 measurements use existing qualified geodesic area implementation; projected length is planar, area is equal-area projected geometry. Require user-specified source metadata, not automated fact checks. I2 rate = numerator / denominator * scale; zero denominator or missing values yield null with explicit reason, never 0. Uncertainty intervals supplied for the final transformed value, not inferred probability. Quantile classes use nearest-rank cuts with duplicates removed, and fixed all-time domains. I4 cell mass integrated across each rectangular cell, not a center sample; renormalization is per-source truncated mass, no claim of boundary-unbiased density. All geographic layers use supplied projected coordinates; synthetic example clearly marked, no navigation. Local input document 10 MiB, explicit resource caps and no arbitrary executable input. Single-process optimistic writes; no distributed architecture or cross-process locking claim. H restrictions remain. I gates open until execution.

## Evidence and repair ledger
- 47103997073: initial I1/I2 scoped suite passed.
- 47104220521: I3/I4 scoped suite passed, including analytic Gaussian integral and directed OD balances.
- 47104694258: linked demo rejected valid large projected metre coordinates because the generic CRS84 vertex counter validated them as degrees. Repair: separate bounded projected coordinate validation/counting; preserve strict geographic validation and test the original large-coordinate failure. Rerun dependent gates.
