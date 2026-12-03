# Production workflow

## Environment and authoring

Use `./atlas.sh` (Ubuntu) or `.\atlas.ps1` (Windows) after the documented installation, or run `python -m aetheratlas.cli` from the active project venv. The examples below use the installed `aetheratlas` command. Run `aetheratlas doctor`, `aetheratlas examples list` and the relevant --help before writing files. Read docs/INSTALL.md and actual schema files in schemas/. Do not download dependencies without the user's approval. Start with low/draft, then use HD or 4K where the selected engine supports it.

### Path A — genuinely animated cartographic film

```bash
aetheratlas new production/map --template mediterranean-passages
aetheratlas inspect production/map --frame 0 --json
aetheratlas validate production/map --strict
aetheratlas render production/map --frame 0 --profile draft --out production/opening.png
aetheratlas video production/map --profile hd --resume
```

Adapt project.json to the user's brief using the strict project schema. Inspect real map coordinates and source IDs, modify the timeline and keyframes, and validate after changes. Exact duration = settings.frames / settings.fps; scenes partition [0,frames). To change duration, adjust the entire scene partition, keyframes, captions and relevant route/year transitions coherently. Use new output directory or explicit authorized overwrite if a prior export is incompatible. The output MP4, SRT, poster and segment manifest are under the workspace exports directory. Do not claim that a series of held still plates animates a map.

### Path B — cinematic composer

```bash
aetheratlas cinema demo production/cinema --seconds 1
aetheratlas cinema inspect production/cinema
aetheratlas cinema frame production/cinema --frame 0 --profile draft --out production/globe.png
aetheratlas cinema movie production/cinema --profile hd --out production/cinema-film --resume
```

The example requires optional terrain dependencies and creates four shots; seconds is duration per shot, not entire film. It includes synthetic DEM terrain, not real terrain. For actual productions use cinema init/edit and the cinema-film-v1 schema, preserve shot/source contracts, total frame count, camera keys and optional local narration. The plate shot references an existing map frame; it is not a continuous animated map sequence. A cinema movie returns film.mp4, captions.srt, poster.png, contact.png, manifest.json. The default SRT contains shot titles, not a word-level speech transcript.

### Path C — authored held-map documentary

Write script.json using the committed script schema (inspect schemas/ and the actual Script/Beat models in aetheratlas/script_plan.py). A minimal beat has id, start_frame, end_frame, source_frame, caption, narration, source_ids and status. Optional feature_ids and year must resolve at the selected source frame. Match FPS to the map; beats exactly partition output frames; documented claims must not promote qualified geography. For movie, captions <=120 chars and <=100 beats per chapter. For cinematic drafts script batch exports plates only; script movie supports kind=map, not arbitrary cinematic scripts.

```bash
aetheratlas script lint production/story.json production/map
aetheratlas script batch production/story.json production/map --out production/plates
aetheratlas script movie production/story.json production/map --profile hd --out production/map-film --resume
```

The map film holds selected source frames in editorial beats. Use Path A for moving route/camera sequences. For audio see narration.md. External editorial assembly may combine separately rendered verified clips through FFmpeg with explicit frame rates and source records; do not invent native interoperability.

## Verification and delivery

- Use draft previews at first, middle, last and transitions. Inspect actual image content when vision tools are available; report unavailable visual review instead of claiming it.
- Inspect manifest frame count, width, height, FPS, source inventory and hashes. Use ffprobe -v error -count_frames -show_streams -show_format -of json FILM.mp4 to independently verify stream and duration. For stronger exact PTS, use aetheratlas.video.checked_video with manifest dimensions/FPS/frame count; it checks H.264, yuv420p, BT.709 and exact frame presentation timestamps.
- For cinema/script movie, verify manifest files using file_sha. For standard video, inspect and verify the segment manifest with aetheratlas.segment.read_segment.
- For requested 1080p landscape or portrait, check dimensions, not profile name alone. Native dimensions may differ; choose actual project settings.
- Give exact paths, duration, resolution, frame count, narration status, captions, source qualification and test evidence. Do not declare a full vendor session test without actually running that vendor.
