# Architecture and contracts

```mermaid
flowchart TD
    J[Project JSON / SDK / CLI / browser studio] --> V[Strict model and source validation]
    V --> D[Pinned data registry and local content hashes]
    D --> G[GEOS seam normalization and geometry]
    G --> P[PROJ projection and camera]
    V --> T[Discrete chronology and film clock]
    T --> P
    P --> L[Deterministic scene compiler]
    L --> S[Shared SVG display list and outlined Noto text]
    S --> SVG[Vector SVG]
    S --> PNG[CPU Skia PNG]
    PNG --> F[Verified H.264 chunks and FFmpeg]
    F --> M[MP4 / SRT / poster / source manifest]
    SVG --> M
```

Project schemas are strict, extra fields rejected. Canonical serialization is sorted UTF-8 JSON with finite IEEE-754 decimal roundtrips. SHA-256 tracks actual workspace data and normalized project. The upstream Natural Earth raw land blob is retained; an explicit source-specific repair for a zero-area ring spike records before/after hashes and area delta. The basemap is physical modern land, not political or historical borders.

Projection engine: WGS84/CRS84, always-XY PROJ. Plate carrée EPSG:4087, Mercator EPSG:3857 cutoff, Equal Earth EPSG:8857. Seam splitting uses GEOS; polygons retain holes and disjoint components. Adaptive projected chord samples use a scale-dependent tolerance; this is a bounded sample criterion, not a proof over all curves. Near-antipodal geodesics require waypoints. The camera is affine in projected metres; paired center keys share timestamps/easing; across-seam shots require a cut/meridian change. The optional local scale bar uses ellipsoidal ground distance.

Film clock uses integer frames; years use astronomical numbering and half-open validity intervals. Unknown intervals are explicit. Crossfade artworks render old/new snapshots separately; exact state and picking never fabricate a new boundary. Factual events carry sources; current land never certifies historic boundaries. Thematic bins are fixed across a comparison; null is hatch, zero is a value; symbol area is proportional.

Renderer is one deterministic SVG display list, rasterized by Skia on CPU. Fonts are pinned Noto outlines; text does not rely on remote or installed fonts. Greek and Latin supported, complex-script shaping not claimed. Source/legend data is preserved in still sidecars and segment manifests.

Studio is one local workspace per server; bind 127.0.0.1, validate Host/Origin/session token, bounded body, no arbitrary path endpoint. UI saves validated project revisions; concurrent uncooperative external file writers are not transaction participants. Job snapshots hold parsed geometry and model; media bytes are locked and hashed. The video pipeline uses one CPU worker, bounded chunks, explicit FFmpeg and ffprobe, local-only narration, safe generated cache paths, verified codec/dimensions/rate/frame count, no silent GPU/encoder fallback. Cache limit default 512 MiB, configurable; purge is explicit. No network services needed after install.
