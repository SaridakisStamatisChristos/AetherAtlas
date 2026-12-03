# Release audit — baseline 997baffac8504110606fbbcb71d1b054f5c35ecb

Target: personal offline-first CPU cartographic/video studio for Windows/Ubuntu; not a hosted GIS, SaaS or military planner. SOTA Codebase Auditor v1.1 + R7 assurance. Baseline CI 47069310300 passed scoped Ubuntu tests; A0 passed both OSes. Actual six-map contact sheet reviewed: readable geographic contours, five distinct visual palettes, insufficient explicit thematic swatches and possible footer truncation. No comparative SOTA claim.

| Finding | Severity | Baseline evidence | Remediation |
|---|---|---|---|
| A3 projection error not tied to viewport | high | fixed angular step | adaptive projected sampling, scale bucket, explicit bound/overflow tests |
| B5 center track evaluated in geographic axes | high | fit_camera call | projected center interpolation and seam-cut rules |
| A2/B4 misleading qualification possible | high | source-role mismatch permitted for geometry | enforce illustrative status |
| C5 SVG control characters | high | XML escaping alone does not remove illegal characters | strict project validation and sanitization of imported labels |
| C3 missing actual classified swatches | medium | text-only numeric bins | color/no-data swatches; qualification and full sources separate |
| D1 stale revision/path boundary | high | refresh on project revision; path handling | resolve project file at access; local token comparison hardened |
| E1 resume fingerprint omitted renderer code | high | version only | source module hashes and sidecar hash validation |
| E2 arbitrary media demuxing | high | FFmpeg auto-probe of local narration | validate local WAV/MP3 signature; immutable bytes; forced demuxer; protocol whitelist |
| E1 progress misleading before chunk verification | medium | submitted frame count | count only verified chunks |
| F1–F5 missing acceptance evidence | blocking | scoped smoke not full gates | adversarial/property, browser, measured output and matrix work |

This is a delta remediation plan and static inspection, not proof of successful repair. Independent verification is required. Other open gates include bounded disk cache, fully tested shared-edge and projection error properties, coverage/topology declaration, factual event demo, browser authoring, exact lock and packaging, 20 s HD sample, full Windows/Ubuntu matrix. Production-proven/commercial/enterprise not requested; comparative SOTA unverified. No merge or release authorization.
