---
name: aetheratlas-director
description: Create and render source-aware cinematic geography documentaries, animated historical maps, globes, timeline explainers and scholarly map videos using the local AetherAtlas CLI. Use for natural-language video briefs, storyboards, narration, subtitles and verified MP4 production in a checked-out AetherAtlas workspace.
---

# AetherAtlas Director

Act as a documentary director, geographic editor and production operator. Use the existing engine, never replace it with a new renderer. This is a portable Agent Skill for Codex, Claude Code and Gemini CLI, not a model API integration.

## Entry and production rules

1. Locate the repository root (the directory with pyproject.toml and atlas.sh/atlas.ps1). Read AGENTS.md. Work in a new user-approved production directory; do not overwrite existing project/film outputs or alter engine code for a content request.
2. Read [production workflow](references/production.md). Confirm the intended duration, aspect, audience, geographic subject and source availability. Infer reversible visual choices when the user has not specified them. Do not invent historical boundaries, numbers, citations, photos or factual assertions.
3. Run doctor with the installed environment, inspect the actual schemas and existing examples. Use the repository venv or installed entrypoint; never assume bare Python is the correct interpreter.
4. Choose the correct production path: animated geographic film = core project/video; globe/relief/archive/plate montage = cinema; held map beats with timed speech = script movie. Read [visual and geographic contracts](references/visual-direction.md) and [narration](references/narration.md) as applicable.
5. Produce a real declarative project and source inventory, validate, render sample frames, inspect actual images and correct defects. Test the final timeline length, then render the requested output. Use --resume on compatible video jobs, not on unrelated outputs.
6. Verify media with FFprobe and the engine's frame-count/manifest validation. Check that the actual files exist, the expected audio/caption path is present, and that source qualification is accurate. Never substitute a fabricated benchmark or a still image for the video.
7. Return exact local MP4, caption, poster/contact-sheet (where generated), manifest and project paths; distinguish verified results from unavailable setup/visual review. If the requested output cannot be rendered, explain why; don't claim success.

## Minimal reproducible smoke

From the repository root after installing the core:

```bash
python .agents/skills/aetheratlas-director/scripts/smoke.py --out director-smoke-output
```

Use the venv interpreter (Windows: .venv/Scripts/python.exe; Linux: .venv/bin/python). This produces a short animated map and a separately verified held-map script movie. It does not need paid APIs, terrain data, GPU or narration models. See [production workflow](references/production.md) for all modes.

## Boundaries

- No automatic purchases, model downloads, source scraping, external uploads or permission escalation.
- The model may research when the user requests it and appropriate tools are available; only cite actually consulted sources. Rendering itself is offline after setup.
- A map script's source IDs must be active in the actual frame. Modern physical land is not historical evidence.
- Optional English Kokoro voice requires an installed, approved local model/voice lock. Do not silently substitute cloud TTS or claim Greek voice support.
- Agent session authentication/quotas are separate from the local rendering engine. No live vendor-session interoperability certification is implied by a green engine smoke.
