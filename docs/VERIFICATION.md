# Verification evidence

- Initial repository empty; no prior CI. Initial README only on main. All application work remains on feature/aetheratlas-v1.
- A0: 47065518006 YAML parse failure; repaired quoting. 47065613192 Windows pass/Linux missing libEGL; repaired Linux EGL/GL setup. [47065786693](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47065786693) Windows and Ubuntu pass; actual A0 plate visually reviewed.
- [47067225514](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47067225514): 6 passed/7 failed; pinned land ring zero-area spike + Skia encoder signature. Exact source raw blob preserved and repair audited. [47067580992](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47067580992): 12 passed/1 failed SVG buffer lifetime; retained buffer.
- [47069310300](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47069310300): scoped green after BT.709 metadata repair.
- [47071416325](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47071416325): adaptive projection/provenance/resume/security audit repairs pass.
- [47071815928](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47071815928): 30 tests pass; cited event and snapshot ghost tests; actual gallery inspected.
- [47072956558](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47072956558) and [47073341083](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47073341083): resource and recovery repairs pass; 35 tests at latter revision.
- [47073754372](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47073754372): browser install failed because ubuntu-latest moved to unsupported Ubuntu 26.04. Pinned Ubuntu 24.04 LTS.
- [47074015797](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47074015797) and [47074224998](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47074224998): browser harness attempted CSP-blocked JS eval; application CSP preserved, harness switched to locator polling. Latter 37 tests passed including exact PTS, true color transfer and alpha; generated schema/example/preview files preserved from successful steps.
- [47074689360](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47074689360), SHA 12701de1d0501f91dc0a30a61dbfad1cd9046854: **green**. 37 tests; actual Chromium edit/theme/undo/redo/pick/key/reload/export; independent simple geometry SVG parity; real 48-frame HD landscape and portrait clips; all six previews; real benchmark. [Evidence artifact](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47074689360/artifacts/15703521567).

## Measured scoped performance
Ubuntu 24.04 hosted runner, CPython 3.11, 127 Natural Earth land features, 5,143 vertices, seed 42. End-to-end compile + PNG, 24 sampled frames per profile; no comparator or SOTA throughput claim.

| Profile | Median | p95 |
|---|---:|---:|
| 960x540 draft | 121.40 ms | 123.76 ms |
| 1920x1080 HD | 171.28 ms | 184.27 ms |

Cold Atlas construction 0.01819 s. Peak Python process RSS 135,921,664 bytes (does not include FFmpeg child RSS). Real 2 s landscape clip 10.07165 s; portrait 10.16367 s. 48 frames each, H.264, exact PTS, BT.709. No extrapolated speed asserted for a large map. Benchmark JSON in evidence artifact.

Local supplementary CPython 3.13 Skia wheel was available, but local Chromium navigation was blocked by the host browser administrator policy; target Ubuntu Chromium CI succeeded independently. CPython 3.13 is not a supported release target. No external runtime bridge executed for OmO; native fallback was used.

Full exact-revision Windows/Ubuntu matrix and 20 s HD sample are configured in release.yml. Read actual run results before claiming verification.

## Windows checkout regression

Run 47075821314: Ubuntu completed the entire integration lane, including the full HD sample, wheel build, isolated offline install and installer. Windows passed provisioning, dependency resolution, lint and SDK type checking but failed 22 tests at the same bundled OFL.txt integrity check (15 passed). The committed OFL blob still matches its upstream pin. Windows checkout line-ending conversion is the root-cause candidate; enforce LF for normal text and disable text conversion on byte-addressed bundled assets and example datasets. Preserve all original data hashes and assertions. Re-run the complete matrix before release.


## Closure campaign

- [47076961140](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47076961140), 0f6d650: full Windows/Ubuntu green (37 tests each); Windows checkout binary attributes repaired pinned asset integrity.
- [47078829674](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47078829674), c2acf21: both platforms green; reversed adaptive edge samples identical; partition validation, WGS84 area, duplicate labels.
- [47079220428](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47079220428), 1784724: regression exposed initial date key incorrectly counted as a snapshot change. Corrected at c00e415; scoped [47079741982](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47079741982) green.
- [47080653755](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47080653755), 20d19d3: complete Windows/Ubuntu integration green; atomic paired keys, exact split, SRT, source card motion, live revision verification.
- [47081399146](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47081399146), d8ed9b657c0d0e2014f84f543047e20529105ded: both platforms **58 passed, 5 warnings**; cross-platform ten-plate comparison passed, all required jobs green. [Scoped evidence](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47081399331/artifacts/15706442263): actual browser key edits/move/delete, layer locks, source and GeoJSON imports, split, SRT, undo/redo, map pick, reload, cancellation/resume and verified MP4 export. Simple geometry Chromium/Skia parity 100%; ten real theme plates minimum 99.9967% of pixels within 20 channel levels, maximum MAE 0.0668. All ten plates inspected visually (landscape and portrait).
- d8ed9b6 scoped benchmark, hosted Ubuntu 24.04 x86_64, 4 logical CPUs, Python 3.11.18, seed 42, 127 features/5143 vertices: draft p50 42.73 ms/p95 43.78 ms; HD p50 98.96 ms/p95 99.96 ms; cold 0.02143 s, peak Python RSS 137019392 bytes, 48-frame HD landscape 6.97 s / portrait 6.93 s. These are sample-size observations, not general or comparative performance guarantees.
- 98d3c28: adds interrupted-manifest recovery, durable chunk progress, portable filenames and injected disk failure. 8eafdb3 and successor add explicit optional altitude diagnostics, source-first overlap tests, equatorial envelope, polar clipping, ten-second draft proof and target-size synthetic benchmark (100100 synthetic ring positions plus base). These new changes require exact-revision CI confirmation. No test threshold relaxed.

The final candidate is not certified by the earlier green runs; obtain the exact-head release matrix, inspect benchmark artifacts, and record any measured target shortfalls. Unsupported polar area, active-fade splitting, and nonportable paths are rejected explicitly.

## Campaign L final candidate
Scoped evidence: [47137927089](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47137927089) repaired latest-frame browser parity, [47139622835](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47139622835) cross-platform serializer/reader, [47140662114](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47140662114) frozen frame jobs and [47143738529](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47143738529) projection/overlay and optional GPU fallback. Exact new A–L matrix, actual 24-frame dense capacity and installed-wheel L smoke pending. GPU hardware unverified; no distributed claim. Review contact-sheet artifact and retain conditional disposition until evidence and scope limits are accepted.
