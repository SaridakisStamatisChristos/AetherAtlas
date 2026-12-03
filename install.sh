#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3.11 >/dev/null; then
  echo "Install CPython 3.11 and python3.11-venv first." >&2; exit 3
fi
echo "Ubuntu prerequisites: sudo apt-get install libegl1 libgl1 ffmpeg"
python3.11 -m venv .venv
.venv/bin/python -m pip install -c requirements-lock.txt .
.venv/bin/python -m aetheratlas.cli doctor
