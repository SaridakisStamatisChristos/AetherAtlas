# AetherAtlas

**Offline cinematic cartography and historical geography studio.**

A frame-addressed, CPU-rendered engine for maps, documentary clips and source-aware historical geography. A browser editor and Python/CLI workflow use the same validated project format. No cloud API, GPU, Blender or live map service is required after installation.

> Development branch: v1.0 acceptance is evidence-gated. Do not treat an implementation or scoped green run as release certification.

## Architecture

```mermaid
flowchart LR
    A[JSON / Studio / CLI] --> B[Validation + provenance]
    B --> C[GEOS + PROJ]
    B --> D[Film clock + historical state]
    C --> E[Scene compiler]
    D --> E
    E --> F[Shared SVG display list]
    F --> G[SVG]
    F --> H[CPU Skia PNG]
    H --> I[FFmpeg MP4 + SRT + manifest]
```

## Visual language

| Theme | Character |
|---|---|
| Vintage Atlas | Parchment, serif typography, oxblood and fine framing |
| Cinematic Dark | Deep slate, brass, restrained documentary graphics |
| Editorial Dossier | Ivory cards, source-conscious editorial styling |
| Modern Analytical | Clear quantitative bins, swatches and null-data treatment |
| Ink Engraved | Cream, monochrome engraved hatching and fine rules |

![Actual six-map gallery](docs/gallery/contact-sheet.jpg)

| Vintage Atlas | Cinematic Dark |
|---|---|
| ![Actual Mediterranean render](docs/gallery/mediterranean-passages.jpg) | ![Actual portrait trade network](docs/gallery/trade-network.jpg) |

![Actual sourced historical event map](docs/gallery/archival-dossier.jpg)

Actual engine-generated stills, not mockups. The expanded five-theme × two-aspect gallery and independent browser/cross-OS parity checks passed at `d8ed9b6` in [integration run 47081399146](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47081399146). The final closure revision requires its own CI result.

## Get started

See [installation and CLI](docs/INSTALL.md). After installation:

```bash
aetheratlas doctor
aetheratlas new mediterranean --template mediterranean-passages
aetheratlas preview mediterranean
aetheratlas render mediterranean --frame 150 --format svg --out still.svg
aetheratlas video mediterranean --profile hd
```

Windows: use the same commands via ` .\atlas.ps1 ` after `install.ps1`. Ubuntu: `./atlas.sh` after `bash install.sh`. Open the local studio at http://127.0.0.1:8765.

## Examples

| Project | Demonstrates |
|---|---|
| mediterranean-passages | Real geographic locations, clearly illustrative waypoint connections, 20 s |
| historical-snapshots | Fictional territory, BCE/CE, exact dated snapshots and visual-only fades, 30 s |
| trade-network | Portrait, illustrative quantities and proportional symbols, 20 s |
| data-atlas | Manual classification, zero versus missing, 10 s |
| archival-dossier | Cited IOC events in 1894, 1896 and 2004, not reconstructed borders, 20 s |
| world-seam-and-holes | Equal Earth, dateline, holes, 5 s |

All six ready-to-edit directories are under [examples/](examples/). Use `aetheratlas new NAME --template TEMPLATE` to create a fresh independent workspace. Versioned contracts are under [schemas/](schemas/).

## Authoring and geographic contracts

- The browser studio supports scene splitting at integer frames, atomic paired camera key edits, layer locks (authoring aids, not access control), a timeline ruler, source/GeoJSON import, and SRT captions.
- Declare partition coverage with the GeoJSON foreign member `"atlas_topology": {"type":"partition","footprint": ...}`, where the footprint is a Polygon or MultiPolygon geometry. The union must match and boundaries must be valid.
- Optional altitude is ignored with a diagnostic; coordinates remain CRS84 2D. WGS84 polygon area includes holes and rejects pole-touching or ambiguous large polygons. No distance or area is inferred from screen pixels.
- Explicit `low` rendering profile caps the long/short dimensions at 640/360 without omitting features. Draft and HD are separate profiles.
- Scene splits preserve frame values by baking keys only where a cut interrupts interpolation. Splitting inside an active historical snapshot fade is rejected, rather than altering the historical state. A maximum of 100,000 project keys applies.
- Export resume accepts completed chunks and interrupted final publication only after fingerprint, companion hashes and exact video validation.

```bash
aetheratlas data srt mediterranean captions.srt --source illustration --replace
aetheratlas video mediterranean --profile low
```

## Campaign G — advanced cartography

Optional features extend the CPU-first engine without requiring the new dependencies for A–F core operation.

```bash
python -m pip install -c requirements-lock.txt -e '.[terrain,print]'
aetheratlas pack list
# First explicitly obtain the desired GeoJSON files from the pinned Natural Earth source.
aetheratlas pack prepare /path/to/natural-earth-vector/geojson my-pack ne_50m_land ne_50m_coastline
aetheratlas pack verify my-pack
aetheratlas pack install my-pack mediterranean ne_50m_land
aetheratlas render mediterranean --profile draft --lod-pixels 0.5 --out detailed.png
aetheratlas data topojson mediterranean regions.topojson --object regions --id regions --source illustration
aetheratlas terrain prepare local-dem.tif terrain-pack --license "Your data license" --locator "Source identifier" --datum "Declared vertical datum"
aetheratlas terrain render terrain-pack --epsg 32634 --bounds 500000 3990000 510000 4000000 --width 960 --height 540 --contours 100 200 300 --out elevation.png
aetheratlas print mediterranean --out print-atlas
```

The projection selector adds Albers and Lambert conformal (allowlisted `lat_0/lat_1/lat_2`), Robinson and equatorial spherical orthographic preview. No hidden CRS substitution. Orthographic hides the far hemisphere, not arbitrary geometry. Distortion and scale are local. High-resolution packs retain pinned raw bytes and source attributes, with modern admin data explicitly distinguished from historical borders. Importing a new land pack hides the prior land layer in that scene; the old dataset remains intact.

Print plans support A4/A3, portrait/landscape, physical bleed and margins, ordered frame plates, independent inset extents, local geodesic scale, SVG pages and PDF with an index and full source appendix. The PDF uses vector glyph outlines, not searchable fonts. Terrain is a separate georeferenced raster/contour export workflow; contour GeoJSON can be imported into a map. No real terrain is bundled or invented. Explicit 0–2 px LOD is optional; default output remains unsimplified. See [Campaign G ledger](docs/CAMPAIGN-G.md) for precise evidence and limitations.

## Campaign H — historical evidence laboratory

The separate local lab preserves the film's existing astronomical-year timeline. It supports explicit Gregorian/Julian civil dates, uncertain occurrence and span bounds, accent-aware gazetteer candidates, append-only identity confirmations, original local reference scans with rights declarations, affine/projective controls with held-out residuals, digitized polygons and holes, source-linked evidence graphs and side-by-side interpretations.

```bash
aetheratlas history demo athens-study
aetheratlas preview athens-study
# Open History lab in the local browser.
aetheratlas history query athens-study
aetheratlas history audit athens-study
aetheratlas history view athens-study --out athens-evidence
aetheratlas history pack athens-study --out athens-1896.history.zip
aetheratlas new replay-study --template archival-dossier
aetheratlas history replay replay-study athens-1896.history.zip
aetheratlas history view replay-study --out replay-evidence
```

For an existing workspace: `aetheratlas history init WORKSPACE` or `aetheratlas history init WORKSPACE --migrate-v1`. See `aetheratlas history --help` and [Campaign H contract](docs/CAMPAIGN-H.md). The demo compares two attributed Athens 1896 participation accounts and preserves equivalent Gregorian/Julian opening dates; neither count is automatically selected as truth. No historical city or stadium polygon is invented. Print/export snapshots show the exact query and full source bibliography. The raw reference images are preserved, and all digitized regions are explicitly approximate. Calendar-free dates cannot be silently converted to day-level evidence.

## Evidence and contracts

- [Architecture and contracts](docs/ARCHITECTURE.md)
- [A0 source reuse audit](docs/REUSE_AUDIT.md)
- [SOTA codebase audit](docs/AUDIT.md)
- [Campaign ledger](docs/CAMPAIGNS.md)
- [Verification ledger](docs/VERIFICATION.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Modern Natural Earth land is a physical reference, not historical/political boundary evidence. Historical claims require sources. Synthetic examples are explicitly illustrative. Original project code has no new redistribution license granted; bundled third-party licenses remain intact.

## Campaign I — quantitative geographic lab

A separate CPU-only analysis document supports explicit WGS84 geodesic measures, EPSG:6933 planar spatial joins and overlays, rate/denominator transformations and fixed classes, civilian directed OD observations, analytically integrated Gaussian density and linked map/chart/table views. Missing data stays missing; no automatic navigation or inferred historical geography.

```bash
aetheratlas analysis demo quantitative-study
aetheratlas preview quantitative-study
# Open Analysis lab in the local browser.
aetheratlas analysis query quantitative-study
aetheratlas analysis view quantitative-study --out quantitative-evidence
```

Use `analysis init WORKSPACE FILE.json` for sourced inputs, `analysis inspect WORKSPACE` for its revision, and `analysis edit WORKSPACE FILE.json --revision REVISION` for validated edits. The optional `--query` JSON selects time, comparison time, visible regions and selected region. Exports include current/comparison/series CSV, report, exact input, SVG/PNG and hash manifest. See [Campaign I](docs/CAMPAIGN-I.md) and generated analysis schemas. Synthetic examples are explicitly illustrative. The existing film and historical lab are not modified.

## Campaign J — cinematic globe and long-form composer

A separate `cinema.json` film supports CPU authalic-sphere orthographic views, visible-hemisphere route clipping, rotating camera splines, depth-buffered DEM relief (projected metre grid, explicit exaggeration), original editorial paper stacks, inset globes, timeline callouts and source-declared local photos. Map plates reuse the existing renderer; projection changes are labelled editorial cuts/fades, never fabricated geographical morphs. The SVG carries explicitly rasterized globe/DEM/photo planes with vector typography; transparent PNG/SVG plates are supported.

```bash
# Install the existing optional terrain dependencies first.
python -m pip install -c requirements-lock.txt -e '.[terrain,print]'
aetheratlas cinema demo cinematic-study --seconds 10
aetheratlas preview cinematic-study
# Open Cinema from the local studio.
aetheratlas cinema frame cinematic-study --frame 12 --out globe.png
aetheratlas cinema movie cinematic-study --out documentary --profile hd --resume
aetheratlas cinema movie cinematic-study --out globe-4k --profile 4k --shot earth --resume
```

The movie composer maintains frame-verified shot chunks, invalidating changed shot inputs while retaining unrelated chunks; optional WAV/MP3 narration, exact frame timestamps, captions, poster, contact sheet and timing/source manifest. Author through the validated JSON editor or CLI (`cinema init/inspect/edit`); browser supports shot selection and frame seeking, long render jobs use CLI. See [Campaign J](docs/CAMPAIGN-J.md). The demo's elevation is explicitly synthetic; no authentic historical archive or photo is invented. CPU-only; no Blender or external map service.

## Campaign K — documentary and scholarly exchange

Export immutable, source-attributed still/transparent map plates or verified video segments, then use an independent standard-library adapter package. No consumer installation is needed for Atlas itself.

```bash
python -m pip install -e ./adapters
aetheratlas exchange plate mediterranean --profile hd --hold-frames 90 --out map-plate
atlas-exchange verify map-plate
atlas-exchange adapt map-plate aetherscholar --out scholar-figure
atlas-exchange adapt map-plate aetherpaper --out paper-scene
atlas-exchange adapt map-plate docuframe --out documentary-beat
aetheratlas exchange clip PATH_TO_SEGMENT_MANIFEST --out map-clip
atlas-exchange adapt map-clip aetherscholar --out animated-figure
aetheratlas script --help
aetheratlas narration --help
```

Use a high-resolution native or cinematic 4K plate and its vector SVG for print workflows; figure IDs, bibliography, original checksums, and linked PNG/MP4 remain in the adapter output. Use the stable figure ID in the book's Markdown, HTML or LaTeX cross-reference. Native AetherPaper image scenes, MotionStudio still media import, DocuFrame photo beats, standalone HyperFrames and Scholar text import were exercised against pinned consumer versions. Atlas does not claim native AetherRendering or AetherCartoonStudio timeline import. For those consumers use the portable media assets. Optional local Kokoro requires explicit model/voice acquisition and a verified local lock; English only, no automatic download or cloud fallback. See [Campaign K contracts and exact evidence](docs/CAMPAIGN-K.md). The full integration matrix is required before consolidation.
