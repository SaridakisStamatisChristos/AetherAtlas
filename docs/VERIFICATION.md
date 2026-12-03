# Observed verification
- Target repository initially empty, no workflows or branches. Initialized a README on main and created feature/aetheratlas-v1.
- A0 pinned source/license reads succeeded. First CI run 47065518006 failed before jobs (YAML unquoted wheel-only option); fixed.
- A0 run 47065613192: CPython 3.11 Skia wheel installed both OSes; Windows probe passed; Ubuntu failed import due to libEGL.so.1. Added Linux EGL/GL setup; no assertion removed.
- Local sandbox has Python 3.13, GEOS, PROJ, Pillow and FFmpeg but no Skia, no direct GitHub or package network; GitHub Actions is the target-platform execution environment.
- Natural Earth land and Noto fonts/license: target Git blob SHAs exactly match pinned upstream blobs (verified via GitHub create_blob return).
- The newly generated geographic and temporal kernels have not yet been executed on the target revision. Do not treat file presence as PASS.

- A0 repair run 47065786693 passed on both OSes; Ubuntu plate visually inspected.
- Scoped run 47067225514: 6 tests passed, 7 failed. Root causes: Natural Earth source ring 78 contains a zero-area spike at [-132.710008,54.040009], and Skia encodeToData requires quality argument. Source raw blob preserved. Explicit pinned-source-only GEOS repair with hashes/planar area delta and strict rejection for other imports; stable longitude offset arithmetic; PNG quality argument fixed. Reverification pending.

- Scoped run 47067580992: 12 passed, 1 failed. Pinned land normalization passed; Skia rejected one Mediterranean SVG despite the other examples passing. The temporary Python bytes buffer passed to MemoryStream could be released before SVGDOM parsing; retain bytes for render lifetime and reverify. Exact root cause remains provisional until retest.
