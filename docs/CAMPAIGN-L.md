# Campaign L — performance, extensibility and production research

Stacked development base: K closure candidate ce5dea8. K's exact-revision full integration is a separate acceptance gate; do not merge L before K is verified.

## Contract / current disposition

| Gate | State | Implementation and evidence required |
|---|---|---|
| L1 | IN_PROGRESS | Existing projection, spatial LOD and graticule LRU retained. New bounded encoded preview cache; same immutable snapshot and output contract, exact bytes and scene hashes, source/date/viewport/profile/asset invalidation. Scoped adversarial tests and dense workload benchmark pending CI. Latest-request async prioritization and cancellation under load remain open. |
| L2 | NOT_STARTED | Profile actual representative hot paths first. Differential correctness and measured timing for any optional optimized kernels, always retain reference path. |
| L3 | NOT_STARTED | Optional acceleration with deterministic CPU reference and explicit hardware/backend; GPU hardware evidence required for claims. |
| L4 | NOT_STARTED | Versioned trusted local extension contract, compatibility and failure recovery; no executable code loaded from untrusted projects. |
| L5 | NOT_STARTED | Hashed immutable work units, deterministic frame coverage, worker retry, corruption detection and full release matrix; LAN execution optional and explicitly enabled only. |

L1 decisions: keep cache in process, do not persist or share mutable scene objects. 32 MiB encoded PNG+metadata budget and 16-entry LRU; bounded metadata keys; single-flight lock and no hidden fidelity loss. Independent inspector retains no-render-on-cache-miss semantics. Asset drift fails; changing pinned fonts at runtime requires restart. Studio refresh continues to validate referenced datasets and rejects changed project revisions before returning cached preview. Cold/warm benchmark reports actual times, process peak RSS and hash equality; no performance claim until measured. Server-side latest-priority cancellation and memory attribution beyond encoded bytes are not complete. No new dependencies or GPU claims.
