#!/usr/bin/env bash
# One-time setup on a Mac with Apple Silicon (M1 or later). Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "Install ffmpeg first: brew install ffmpeg"; exit 1; }
PY=$(command -v python3.11 || command -v python3.12 || command -v python3.13 || command -v python3)
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Needs Python 3.10+: brew install python@3.11"; exit 1; }
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
# face and on-screen text reader, and the speaker cut-out (Apple Vision)
if command -v swiftc >/dev/null; then for t in vision_scan matte; do swiftc -O engine/$t.swift -o engine/$t; done
else echo "WARNING: no swiftc (run: xcode-select --install). green-screen and talk-clip won't run, and the reviewer will skip on-screen text checks."; fi
# the speech model, about 1.6 GB, once
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('mlx-community/whisper-large-v3-turbo')" >/dev/null
echo "Engine ready"
