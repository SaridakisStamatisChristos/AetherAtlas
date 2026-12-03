# Campaign L — performance, extensibility and production research

Stacked development base: K closure candidate ce5dea8. K's exact-revision full integration is a separate acceptance gate; do not merge L before K is verified.

## Contract / current disposition

| Gate | State | Implementation and evidence required |
|---|---|---|
| L1 | IN_PROGRESS | Existing projection, spatial LOD and graticule LRU retained. New bounded encoded preview cache; same immutable snapshot and output contract, exact bytes and scene hashes, source/date/viewport/profile/asset invalidation. Scoped adversarial tests and dense workload benchmark pending CI. Latest-request async prioritization and cancellation under load remain open. |
| L2 | IN_PROGRESS | Profile actual representative hot paths first. Differential correctness and measured timing for any optional optimized kernels, always retain reference path. |
| L3 | NOT_STARTED | Optional acceleration with deterministic CPU reference and explicit hardware/backend; GPU hardware evidence required for claims. |
| L4 | NOT_STARTED | Versioned trusted local extension contract, compatibility and failure recovery; no executable code loaded from untrusted projects. |
| L5 | NOT_STARTED | Hashed immutable work units, deterministic frame coverage, worker retry, corruption detection and full release matrix; LAN execution optional and explicitly enabled only. |

L1 decisions: keep cache in process, do not persist or share mutable scene objects. 32 MiB encoded PNG+metadata budget and 16-entry LRU; bounded metadata keys; single-flight lock and no hidden fidelity loss. Independent inspector retains no-render-on-cache-miss semantics. Asset drift fails; changing pinned fonts at runtime requires restart. Studio refresh continues to validate referenced datasets and rejects changed project revisions before returning cached preview. Cold/warm benchmark reports actual times, process peak RSS and hash equality; no performance claim until measured. Server-side latest-priority cancellation and memory attribution beyond encoded bytes are not complete. No new dependencies or GPU claims.

## Observed evidence and L1 continuation
- K closure ce5dea8: full A–K matrix [47133449115](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47133449115) all four jobs succeeded, including Windows and Ubuntu, visual parity, pinned catalog and installed independent adapter. K scoped rerun also green. PR #6 remains unmerged; PR #7 is stacked.
- L1 initial 8d4cb54: [47133985691](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47133985691) succeeded. Actual 227 features / 105,240 vertices, 4 logical CPUs, Python 3.11.18, 207,134,720 bytes peak process RSS. Six frames per profile. Draft median cold 272.19 ms vs repeat-frame 1.989 ms; HD 362.76 vs 2.006 ms. All PNG and scene hashes equal, no fidelity change. This is a cache-hit latency measurement, not novel-frame acceleration.
- L1 continuation: single worker and single latest pending preview, superseded callers get 409, cancelled work is checked at compile/encode/publication boundaries; pending work is discarded and browser manual scrubbing aborts outdated fetches. Playback retains the existing coalescing policy. Native calls are not forcibly interrupted. Tests include deterministic in-flight supersession, queued cancellation, injected exception recovery and real skipped raster encoding. Full browser smoke added to scoped CI. L1 remains pending exact-revision proof.
- L2 preparation: separate instrumented cold sequential workload reports top self-time functions and call counts. No kernel selected until measured profiling evidence. L2–L5 remain open.

## Repair F-L1-01 and measured L2 candidate
Run [47135786071](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47135786071) at b99a53f: lint, all selected Python tests, dense cache benchmark and cold profiler passed. Browser smoke failed only at the mandatory ten-plate parity count: scoped workflow omitted `tools/render_gallery.py`, which release CI runs before browser smoke. Earlier edit/save/pick/export and simple Chromium parity assertions passed. Restore the exact gallery generation prerequisite, retain all ten parity assertions, and add rapid scrubbing plus displayed blob/API equality. Repair pending fresh CI; no weakened gate.

Profiler: numeric serialization 1,181,177 calls / 0.959 s self; geometry generator 578,844 / 0.477 s; Shapely coordinate iteration 687,032 / 0.380 s. L2 candidate uses existing NumPy and Shapely bulk extraction/finite checking only for 64+ two-dimensional coordinates, preserves CPython formatting (including negative zero), and falls back for other inputs. Default reference unchanged. Explicit opt-in `ATLAS_PATH_BACKEND=array` before launch; `reference` restores original. Differential randomized boundary, compound geometry, SVG, PNG and metadata tests; three alternating-order paired fresh-atlas sequential trials, six frames each. Candidate performance and promotion await measured CI evidence. Peak RSS is aggregate, not a per-backend memory comparison. L3–L5 remain open.
