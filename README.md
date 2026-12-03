<div align="center">

![AetherAtlas — geography in motion](docs/gallery/atlas-banner.svg)

# AetherAtlas

**An offline cinematic cartography, historical geography and quantitative research workstation.**

[![A–L release CI](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/workflows/release.yml/badge.svg?branch=main)](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/workflows/release.yml)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Runtime](https://img.shields.io/badge/Runtime-offline-2D8276)](docs/INSTALL.md)
[![Renderer](https://img.shields.io/badge/Renderer-CPU%20Skia-BB9560)](docs/ARCHITECTURE.md)

[Quick start](#quick-start) · [Gallery](#render-gallery) · [Capabilities](#capabilities) · [Architecture](#architecture) · [Evidence](#verification-and-performance)

</div>

AetherAtlas turns local geographic data, historical sources and frame-addressed narratives into beautiful maps, research plates, animated documentaries and scholarly figures. Work in a local browser studio, through a Python SDK or from a repeatable command-line pipeline. All share validated project contracts, pinned geographic inputs and a deterministic CPU rendering core.

**No mandatory GPU, Blender, cloud account, map-tile server or paid API.** After dependencies and explicitly chosen assets are installed, the core operates offline. Built for documentary creators, historians, geographers, educators, analysts and researchers who need reproducible evidence as well as visual polish.

## Render gallery

![Six actual engine-generated example maps](docs/gallery/contact-sheet.jpg)

| Vintage Atlas | Cinematic Dark |
|:---:|:---:|
| ![Mediterranean passages map](docs/gallery/mediterranean-passages.jpg) | ![Portrait exchange network map](docs/gallery/trade-network.jpg) |
| Parchment, serif type, restrained cartographic framing | Dark documentary palette and portrait composition |

![Athens and the modern Olympic revival — source-attributed historical plate](docs/gallery/archival-dossier.jpg)

*These images are real AetherAtlas renders, not interface mockups. The decorative banner and diagrams are documentation graphics. The gallery illustrates the original map renderer; newer historical, analytical and cinematic outputs are included in the [release verification artifacts](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47148681048).*

| Visual theme | Design language |
|---|---|
| Vintage Atlas | Parchment, oxblood, engraved rules, serif typography |
| Cinematic Dark | Slate, brass, cinematic documentary treatment |
| Editorial Dossier | Ivory evidence cards and archival editorial composition |
| Modern Analytical | Clear bins, swatches, null-data distinction |
| Ink Engraved | Cream, monochrome hatching and fine cartographic lines |

## Capabilities

| Workstation | What you can do |
|---|---|
| **Cartography** | Import GeoJSON and TopoJSON; use pinned Natural Earth packs, seven native projection choices, seam-aware geometry, holes, local distortion and scale, optional pixel-bounded LOD |
| **Timeline editor** | Frame-addressed camera movement, paired camera keys, scene splitting, history snapshots, route animation, annotations, captions, undo/redo and revision-aware saves |
| **Historical evidence lab** | Compare sourced interpretations, Gregorian/Julian dates, uncertainty intervals, gazetteer candidates, reference scans, georeferencing residuals and digitized polygons |
| **Quantitative lab** | Geodesic measures, equal-area overlays, rates/denominators, classification, OD observations, density estimates and linked map/chart/table views |
| **Cinematic composer** | Orthographic globes, clipped spherical arcs, camera splines, DEM relief, editorial archive stacks, source-declared photographs, portrait and 4K plates, chapter/shot exports |
| **Publication studio** | Vector SVG, PNG including transparent plates, A4/A3 PDF atlases, source appendix, MP4/SRT, poster, manifests and reproducible workspace packages |
| **Ecosystem exchange** | Portable still/video assets and independent adapter for AetherPaper, AetherScholar, MotionStudio, DocuFrame and standalone HyperFrames workflows |
| **Research rendering** | Bounded preview cache, latest-frame prioritization, optional vectorized path serializer, frozen frame jobs, up to four local CPU workers, verified resume and corruption repair |
| **Local extensions** | Operator-approved hashed data readers, forward/inverse point transforms and transparent overlay components; separately installed optional CUDA globe-lighting experiment |

## Quick start

**Requirements:** Python 3.11 x64 (the primary tested target), FFmpeg with libx264 and ffprobe on PATH. Ubuntu requires EGL/GL shared libraries for importing CPU Skia. Python 3.12 is permitted by package metadata; the cited release CI uses 3.11. Install Python and FFmpeg from trusted sources.

### Ubuntu / Linux

```bash
git clone https://github.com/SaridakisStamatisChristos/AetherAtlas.git
cd AetherAtlas
sudo apt-get update
sudo apt-get install -y python3.11 python3.11-venv libegl1 libgl1 ffmpeg
bash install.sh
./atlas.sh doctor
./atlas.sh new my-atlas
./atlas.sh preview my-atlas
```

If your distribution does not package Python 3.11, use a supported installation method; see [installation guide](docs/INSTALL.md).

### Windows PowerShell

```powershell
git clone https://github.com/SaridakisStamatisChristos/AetherAtlas.git
cd AetherAtlas
py -3.11 --version
ffmpeg -version
ffprobe -version
powershell -ExecutionPolicy Bypass -File .\install.ps1
.\atlas.ps1 doctor
.\atlas.ps1 new my-atlas
.\atlas.ps1 preview my-atlas
```

Open **http://127.0.0.1:8765/** in your browser. The studio operates on the chosen local workspace. The examples below use the `aetheratlas` entrypoint from the installed environment; substitute the platform wrapper if needed.

```bash
aetheratlas validate my-atlas --strict
aetheratlas inspect my-atlas --frame 150 --json
aetheratlas render my-atlas --frame 150 --out map.png
aetheratlas render my-atlas --frame 150 --format svg --out map.svg
aetheratlas video my-atlas --profile hd
aetheratlas video my-atlas --profile hd --resume
aetheratlas package my-atlas --out atlas-package.zip
```

For terrain and print extras, install `python -m pip install -c requirements-lock.txt -e '.[terrain,print]'` in the project environment. Network access is needed for dependency acquisition, not normal rendering.

## AI-directed video production in VS Code

Use **AetherAtlas Director** from OpenAI Codex, Claude Code or Gemini CLI. All three share the same production workflow, native skill discovery paths, real CLI commands and source-aware verification rules. The agent plans the story, authors a validated local project, renders previews, creates a video and verifies the output; AetherAtlas performs rendering locally. No new vendor API or MCP server is necessary.

| OpenAI Codex | Claude Code | Gemini CLI |
|---|---|---|
| [.agents skill](.agents/skills/aetheratlas-director/SKILL.md) | [.claude skill](.claude/skills/aetheratlas-director/SKILL.md) | [.gemini skill](.gemini/skills/aetheratlas-director/SKILL.md) |

Open the repository in VS Code, install the engine and ask: **"Use AetherAtlas Director to create a 60-second cinematic geography documentary. Render and verify the final 1080p MP4."** Optional narration uses a separately approved local Kokoro voice lock. Read the [full agent workflow and smoke instructions](docs/AGENT-DIRECTOR.md). The skill packaging is provider-neutral; authenticated live client sessions are not certified by the CLI smoke.

## Ready-to-edit examples

| Template | Duration | Demonstrates |
|---|---:|---|
| `mediterranean-passages` | 20 s | Real place coordinates; illustrative waypoint routes |
| `historical-snapshots` | 30 s | Fictional polity, BCE/CE, exact dated snapshots, visual fades |
| `trade-network` | 20 s | Portrait composition, illustrative exchange quantities |
| `data-atlas` | 10 s | Classification, proportional marks, zero vs missing |
| `archival-dossier` | 20 s | Cited IOC events in 1894, 1896 and 2004 |
| `world-seam-and-holes` | 5 s | Equal Earth, dateline seam, polygon interior rings |

```bash
aetheratlas examples list
aetheratlas new documentary-map --template archival-dossier
aetheratlas preview documentary-map
```

See [examples](examples/) and [JSON schemas](schemas/). Source-aware illustrative fixtures never certify historical borders or real trade data.

## Architecture

![Architecture diagram: authoring, validation, spatial and temporal compilation, outputs](docs/gallery/atlas-architecture.svg)

The engine keeps authoring separate from deterministic evaluation. Strict Pydantic contracts reject unknown fields, pinned SHA-256 digests identify inputs, GEOS/Shapely handles topology and PROJ handles projected coordinates. Scene compilation produces shared vector display lists, rendered by CPU Skia using pinned Noto outlines. FFmpeg publishes validated H.264 chunks and manifests.

The historical, quantitative and cinematic labs use separate validated documents without rewriting the core film project. The browser binds locally, validates revision tokens and uses bounded latest-request preview scheduling. See [architecture contracts](docs/ARCHITECTURE.md).

## Workstation workflows

### Advanced cartography, terrain and print

Natural Earth packs preserve source bytes and checksums; modern land is not historical boundary evidence. Explicit LOD is optional and capped at two pixels. Supported native projections include plate carrée, Mercator, Equal Earth, Albers, Lambert conformal, Robinson and orthographic. Print plans support A4/A3, orientation, bleed, margins, inset extents, local geodesic scale and source appendix. The PDF uses vector glyph outlines, not searchable fonts.

```bash
aetheratlas pack list
aetheratlas data topojson my-atlas regions.topojson --object regions --id regions --source illustration
aetheratlas render my-atlas --profile draft --lod-pixels 0.5 --out detailed.png
aetheratlas print my-atlas --out print-atlas
aetheratlas terrain --help
```

See [Campaign G](docs/CAMPAIGN-G.md) for pinned pack installation, local DEM preparation and terrain export.

### Historical evidence laboratory

```bash
aetheratlas history demo athens-study
aetheratlas preview athens-study
aetheratlas history query athens-study
aetheratlas history audit athens-study
aetheratlas history view athens-study --out athens-evidence
aetheratlas history pack athens-study --out athens-1896.history.zip
```

Open History in the browser. The demo compares attributed Athens 1896 participation accounts and preserves equivalent Gregorian/Julian dates without automatically selecting one interpretation as truth. Local scans retain rights declarations and controls; digitization is qualified as approximate. Export includes exact query and bibliography. [Historical contracts](docs/CAMPAIGN-H.md).

### Quantitative geographic laboratory

```bash
aetheratlas analysis demo quantitative-study
aetheratlas preview quantitative-study
aetheratlas analysis query quantitative-study
aetheratlas analysis view quantitative-study --out quantitative-evidence
```

Open Analysis in the browser. WGS84 geodesic measures and EPSG:6933 equal-area overlays retain units and denominator semantics. Linked views compare time slices, selected regions, classes and missing observations; CSV, report, SVG/PNG and hash manifest preserve inputs. [Analysis contracts](docs/CAMPAIGN-I.md).

### Cinematic documentary composer

```bash
aetheratlas cinema demo cinematic-study --seconds 10
aetheratlas preview cinematic-study
aetheratlas cinema frame cinematic-study --frame 12 --out globe.png
aetheratlas cinema movie cinematic-study --out documentary --profile hd --resume
aetheratlas cinema movie cinematic-study --out globe-4k --profile 4k --shot earth --resume
```

Open Cinema in the browser. The composer uses authalic-sphere globes, visible-hemisphere route clipping, depth-buffered DEM relief and original editorial graphics. The video pipeline verifies shot chunks, exact presentation timestamps, narration/captions, posters and contact sheets. The demo terrain is explicitly synthetic. [Cinema contracts](docs/CAMPAIGN-J.md).

### Scholarly exchange and local narration

```bash
python -m pip install -e ./adapters
aetheratlas exchange plate my-atlas --profile hd --hold-frames 90 --out map-plate
atlas-exchange verify map-plate
atlas-exchange adapt map-plate aetherscholar --out scholar-figure
atlas-exchange adapt map-plate aetherpaper --out paper-scene
atlas-exchange adapt map-plate docuframe --out documentary-beat
aetheratlas script --help
aetheratlas narration --help
```

Portable plates and verified video segments carry source bibliography, stable figure IDs and checksums. Pinned external-consumer tests demonstrated native AetherPaper image scenes, MotionStudio still media import, DocuFrame photo beats, standalone HyperFrames and Scholar text import. AetherRendering and AetherCartoonStudio use portable assets rather than a certified native timeline importer. Optional Kokoro CPU narration requires explicit model and voice acquisition, an approved local hash lock and English voices; no cloud fallback. [Exchange contracts](docs/CAMPAIGN-K.md).

### Reproducible research rendering and extensions

```bash
aetheratlas render-job prepare my-atlas research-job --profile draft --start 0 --end 24
aetheratlas render-job run research-job --approved-sha256 APPROVED_SHA --workers 2
aetheratlas render-job verify research-job --approved-sha256 APPROVED_SHA
aetheratlas gpu-globe --backend cpu --size 720 --out globe.png
```

Replace APPROVED_SHA with the digest returned by prepare. Local jobs freeze the project, input bytes and runtime identity; per-frame receipts detect damaged outputs. Run again to reuse valid frames and repair corrupt ones. This parallel frame producer is separate from the existing movie encoder.

Review the trusted local scripts in [examples/extensions](examples/extensions/) before creating an approved manifest with `python examples/extensions/prepare_manifest.py tsv_points`. Other examples are `equirectangular` and `frame_label`. Use `aetheratlas extension --help` for reader, projection and overlay commands. No executable code is activated from project files; the subprocess is not an OS security sandbox.

Optional CUDA globe lighting requires compatible CuPy/CUDA installed separately. Run `aetheratlas gpu-globe --backend cuda --device 0 --strict --out globe-gpu.png` on a supported device. Strict mode errors on unavailable or nonconforming GPU output; normal mode reports CPU fallback. Only globe lighting is offloaded; actual GPU hardware performance is unverified. [Performance and extension contracts](docs/CAMPAIGN-L.md).

## Verification and performance

![Measured CPU throughput and validated warm preview latency](docs/gallery/atlas-capacity.svg)

The chart uses recorded release CI measurements, not estimated performance.

| Evidence | Observed result |
|---|---|
| A–L release matrix | [231 passed, 1 skipped per OS at candidate 586f4d5](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47148681048) |
| Main integration | [All four jobs green after consolidation](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47151176811) |
| Optional ecosystem consumers and voice | [All four K jobs green](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47148680888) |
| L scoped portability and preview | [Both jobs green](https://github.com/SaridakisStamatisChristos/AetherAtlas/actions/runs/47148680937) |
| Dense frame job | 24 frames, 227 features, 105,240 vertices; serial/2/4-worker output hashes match within each OS |
| Optional bulk path serializer | 14.5% lower median latency on Ubuntu; 10.9% lower on Windows, with identical per-platform SVG, PNG and scene hashes |
| Validated warm preview | Median 4.73 ms Ubuntu / 5.53 ms Windows, including workspace content verification |

The measurements are specific to hosted four-logical-CPU runners and the stated workload. Throughput does not measure video encoding, GPU acceleration or general large-map capacity. The reference serializer remains default; opt in with `ATLAS_PATH_BACKEND=array` before launch. The GPU test is conditional on actual hardware availability. Review [verification ledger](docs/VERIFICATION.md) and [Campaign L evidence](docs/CAMPAIGN-L.md).

## Scientific and engineering guarantees

- CRS84 longitude/latitude input, explicit projection and seam handling, retained polygon holes and geodesic quantities rather than screen-pixel area.
- Integer frame addressing, half-open historical validity intervals, declared uncertainty and qualified visual transitions. Active historical fades cannot be split silently.
- Missing observations remain missing; symbol area is proportional and comparative classes stay fixed.
- Source/rights declarations, immutable inputs, strict revisions, bounded caches and independent verification of rendered outputs.
- Localhost-only studio; no automatic external data retrieval, mandatory CUDA or project-triggered executable plugins.
- CPU/GPU experiment, optional LAN rendering and native dynamic plugin integration are not fully certified; LAN is not enabled. Trusted extensions currently expose point transforms and separate overlays rather than native custom scene projections. Independent manual review of the final capacity contact sheet remains open.

## Documentation & development

| Reference | Contents |
|---|---|
| [INSTALL](docs/INSTALL.md) | Linux/Windows setup, CLI, export/resume |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Schemas, topology, temporal and rendering contracts |
| [CAMPAIGNS](docs/CAMPAIGNS.md) | A–L implementation history |
| [G](docs/CAMPAIGN-G.md) · [H](docs/CAMPAIGN-H.md) · [I](docs/CAMPAIGN-I.md) | Cartography, history, quantitative labs |
| [J](docs/CAMPAIGN-J.md) · [K](docs/CAMPAIGN-K.md) · [L](docs/CAMPAIGN-L.md) | Cinema, exchange, performance/extension/research jobs |
| [VERIFICATION](docs/VERIFICATION.md) · [AUDIT](docs/AUDIT.md) | Evidence, test gates and residual limitations |
| [REUSE_AUDIT](docs/REUSE_AUDIT.md) · [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES.md) | Provenance, data and dependency licenses |

```bash
python -m pip install -c requirements-lock.txt -e '.[dev,terrain,print]' -e ./adapters
python -m ruff check --select E9,F63,F7,F82 aetheratlas tests tools
python -m pytest -q
python tools/render_gallery.py
```

The A–L implementation history is consolidated on main. The package metadata currently declares **0.1.0**; this README does not declare or tag a new release. Original project code has no new redistribution license granted; bundled third-party licenses remain intact.

<div align="center">

**AetherAtlas — cartography, chronology, evidence and cinematic storytelling in one local workstation.**

</div>
