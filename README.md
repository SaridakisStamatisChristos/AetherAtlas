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

## Evidence and contracts

- [Architecture and contracts](docs/ARCHITECTURE.md)
- [A0 source reuse audit](docs/REUSE_AUDIT.md)
- [SOTA codebase audit](docs/AUDIT.md)
- [Campaign ledger](docs/CAMPAIGNS.md)
- [Verification ledger](docs/VERIFICATION.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

Modern Natural Earth land is a physical reference, not historical/political boundary evidence. Historical claims require sources. Synthetic examples are explicitly illustrative. Original project code has no new redistribution license granted; bundled third-party licenses remain intact.
