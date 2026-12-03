# AetherAtlas Director — model-neutral video production

Open the checked-out AetherAtlas folder as the workspace in VS Code. Install AetherAtlas using docs/INSTALL.md. Use a configured local coding agent with terminal and file access.

| Agent | Project skill location | Start |
|---|---|---|
| OpenAI Codex | .agents/skills/aetheratlas-director/SKILL.md | Ask to use aetheratlas-director (or select it from the skills UI). |
| Claude Code | .claude/skills/aetheratlas-director/SKILL.md | /aetheratlas-director followed by the brief. |
| Gemini CLI | .agents/skills/aetheratlas-director/SKILL.md; mirrored .gemini/skills path | /skills list, then ask to use aetheratlas-director; accept activation if required. |

The canonical .agents folder is mirrored byte-for-byte, not via symlinks, for Windows compatibility. Gemini's shared alias may take precedence. Restart the coding-agent session or reload skills after pulling. Trusted workspaces and normal execution permission are required. No extra API keys are needed by AetherAtlas, but the selected coding agent may require its own account.

Vendor documentation: [OpenAI skill directories](https://developers.openai.com/api/reference/cli), [Claude Code skills](https://code.claude.com/docs/en/skills), [Gemini CLI skills](https://geminicli.com/docs/cli/skills/).

## Same prompt for all three

> Use the AetherAtlas Director skill. Create a 60-second landscape documentary about the Mediterranean as a geographic crossroads. Use accurate local geographic sources, tasteful animated maps, a globe introduction, meaningful camera movement and clear source qualifications. Render draft previews first, inspect the visuals, then export a verified 1920x1080 MP4. Add English Kokoro narration and measured speech subtitles only if an approved local voice lock is available; otherwise report that narration is unavailable. Return exact output paths and verification evidence. Do not modify the engine.

Choose actual animated map or cinematic film workflows; map script movies are held-frame documentary beats, not moving-map animations. The skill includes guidance on composing separately rendered clips and checking exact durations. The user can also choose a silent result.

## One-command engine smoke

From the repository root with its Python environment active:

```bash
python .agents/skills/aetheratlas-director/scripts/smoke.py --out director-smoke-output
```

On Windows use .venv/Scripts/python.exe; on Linux use .venv/bin/python. The smoke produces real short animated and held-map MP4s, validates exact PTS and checks manifests. It deliberately omits optional narration. Its CI job exercises the same command, not actual authenticated Codex/Claude/Gemini sessions. A live agent invocation is still required to certify each client end-to-end.
