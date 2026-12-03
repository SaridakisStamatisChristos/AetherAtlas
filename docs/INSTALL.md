# Installation and first run

CPython 3.11 x64 is the primary target. Ubuntu requires system EGL/GL shared libraries for importing the CPU Skia wheel and FFmpeg with libx264. No GPU is required. Install FFmpeg yourself and ensure ffmpeg and ffprobe are on PATH.

Ubuntu:

```bash
sudo apt-get update
sudo apt-get install -y python3.11 python3.11-venv libegl1 libgl1 ffmpeg
bash install.sh
./atlas.sh doctor
./atlas.sh new my-atlas
./atlas.sh preview my-atlas
```

Use a distribution where Python 3.11 is installed/available; do not install an unverified repository if your Ubuntu distribution does not package it.

Windows PowerShell:

```powershell
py -3.11 --version
ffmpeg -version
ffprobe -version
powershell -ExecutionPolicy Bypass -File .\install.ps1
.\atlas.ps1 doctor
.\atlas.ps1 new my-atlas
.\atlas.ps1 preview my-atlas
```

Open http://127.0.0.1:8765/ in a local browser. Use CLI new/open by starting a preview on the desired workspace directory. The studio does not expose arbitrary filesystem browsing or project ZIP extraction. Each edit is validated and persisted; undo/redo is session-local and a last-good file is retained.

```bash
aetheratlas examples list
aetheratlas validate my-atlas --strict
aetheratlas render my-atlas --frame 150 --format png --out still.png
aetheratlas render my-atlas --frame 150 --format svg --out still.svg
aetheratlas inspect my-atlas --frame 150 --json
aetheratlas video my-atlas --profile hd --workers 1
aetheratlas video my-atlas --profile hd --resume
aetheratlas package my-atlas --out atlas-package.zip
aetheratlas cache purge my-atlas
```

The cache purge command removes only generated video cache and requires no active job; exports remain. Use --cache-mib for larger projects; resume checks source code, environment, assets, data, narration, chunk hashes and media metadata. Existing output requires --overwrite, unless an identical verified export can be resumed. Static figures have companion JSON. Video segments have MP4/SRT/poster/segment JSON.

Runtime is offline. Network is needed only for initial dependency/system installation. A full portable wheelhouse or Windows/Ubuntu clean-install evidence is separately gated in CI. Do not treat instructions as evidence that an unexecuted platform has passed.
