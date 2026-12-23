#!/bin/bash
# Setup (safe to re-run). macOS Apple Silicon recommended; Linux works with faster-whisper.
# Needs Python 3.11 (or uv) and Node 18+.
set -e
SK="$(cd "$(dirname "$0")" && pwd)"; cd "$SK"
command -v node >/dev/null || { echo "Install Node.js 18+ first (https://nodejs.org)"; exit 1; }
# uv venv refuses to touch an existing .venv ("A virtual environment already exists"). Reuse it.
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null; then uv venv --python 3.11 .venv
  else python3.11 -m venv .venv || python3 -m venv .venv
  fi
else
  echo "using existing .venv"
fi
if command -v uv >/dev/null; then PIP="uv pip install --python .venv/bin/python"
else PIP=".venv/bin/pip install"; .venv/bin/pip install -q --upgrade pip
fi
$PIP "mediapipe==1.2.0" "opencv-python-headless==5.0.0.93" "numpy==2.4.6" "imageio-ffmpeg==0.8.1"
if [ "$(uname -s)-$(uname -m)" = "Darwin-arm64" ]; then $PIP "mlx-whisper==0.4.3"; else $PIP "faster-whisper"; fi
npm install --no-audit --no-fund --silent       # puppeteer + its own Chrome for the overlay renderer
chmod +x scripts/*.sh
.venv/bin/python -c "import mediapipe, cv2, numpy, imageio_ffmpeg; print('python ok, ffmpeg', imageio_ffmpeg.get_ffmpeg_exe())"
# Requiring the package is not enough: a truncated Chrome still lets this line pass, then every
# overlay fails in dlopen. verify_chrome.js launches it, and re-extracts with system unzip if not.
node "$SK/scripts/verify_chrome.js"
echo "explainer-short ready"
