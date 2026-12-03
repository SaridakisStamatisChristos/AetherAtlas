# Local narration and subtitles

Optional Kokoro uses CPU with a separately installed pinned kokoro-onnx==0.6.1 and locally acquired model/voices. Only allowed English en-us/en-gb voice pairs are supported. Read aetheratlas/local_narration.py and docs/CAMPAIGN-K.md; inspect actual model and voice paths/licenses. Do not fetch or silently substitute a voice service. Use narration lock --help to create the explicit SHA-256 lock with approved source and license declarations.

```bash
aetheratlas narration verify path/to/voice-lock.json
aetheratlas narration render production/map production/story.json path/to/voice-lock.json --out production/map/voice
aetheratlas script movie production/story.json production/map --narration voice/narration.wav --profile hd --out production/narrated-film --resume
```

Narration output directory must be new; script movie narration path is workspace-relative. Lint the script first. The exact WAV has 24 kHz mono 16-bit PCM, integral samples/frame at supported FPS; overlong phrases fail. Lengthen beats or shorten text; never cut words or silently speed them up. The narration manifest records phrase timing and hashes; voice/captions.srt carries measured phrase-level subtitles. The movie's own captions.srt is a separate shot-title track. Deliver the speech subtitle file separately when speech captions are requested, or explicitly mux it as a soft subtitle into a new derivative and reverify; do not claim word-level synchronization or baked-in captions without an actual verified step. For arbitrary animated/cinematic timelines use a correctly timed local WAV or MP3 as supported by the project schema, not a fabricated narration schedule. No Greek Kokoro support claimed. If assets are missing, render a clearly labelled silent preview or report narration blocked instead of saying the narrated movie is complete.
