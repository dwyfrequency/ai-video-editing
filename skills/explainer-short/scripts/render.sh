#!/bin/bash
if [ -z "${HEAVY_HELD:-}" ]; then   # one heavy job at a time (engine/heavy.py)
  h="$(cd "$(dirname "$0")" && pwd -P)"; while [ "$h" != / ] && [ ! -f "$h/engine/heavy.py" ]; do h="$(dirname "$h")"; done
  [ -f "$h/engine/heavy.py" ] || { echo "engine/heavy.py not found: git pull the repo" >&2; exit 1; }
  exec python3 "$h/engine/heavy.py" run -- bash "$0" "$@"
fi
# render.sh <proj> <slug>: overlay frames (4 Chrome workers, about 1 GB each; WORKERS=2 on a small machine) -> ProRes 422 HQ master -> H.264 upload copy -> QA contact sheet (2 fps)
set -e
SK="$(cd "$(dirname "$0")/.." && pwd)"; PROJ="$(cd "$1" && pwd)"; SLUG=$2; PY="$SK/.venv/bin/python"
FF=$($PY -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())")
read OUT N < <($PY -c "import sys; sys.path.insert(0,'$SK/scripts'); from common import load_plan; p=load_plan('$PROJ'); print(p.OUT, p.N)")
mkdir -p "$OUT" "$PROJ/out" "$PROJ/work/sheets" "$PROJ/work/ov"
$PY "$SK/scripts/build_overlay.py" "$PROJ"
mkdir -p "$PROJ/work/caps"; node "$SK/scripts/render_overlay.js" "$PROJ/work/overlay.html" "$PROJ/work/caps" caps
find "$PROJ/work/ov" -name '*.png' -delete; rm -f "$PROJ"/work/ov-worker-*.log; W=${WORKERS:-4}; STEP=$(( (N + W - 1) / W ))
declare -a pids
for ((i = 0; i < W; i++)); do A=$((i*STEP)); B=$(( (i+1)*STEP < N ? (i+1)*STEP : N ))
  [ "$A" -ge "$B" ] && continue
  node "$SK/scripts/render_overlay.js" "$PROJ/work/overlay.html" "$PROJ/work/ov" "$A" "$B" >"$PROJ/work/ov-worker-$i.log" 2>&1 &
  pids[$i]=$!
done
fail=0
for i in "${!pids[@]}"; do
  if ! wait "${pids[$i]}"; then
    echo "overlay worker $i failed:" >&2
    cat "$PROJ/work/ov-worker-$i.log" >&2
    fail=1
  fi
done
got=$(find "$PROJ/work/ov" -name 'o*.png' | wc -l | tr -d ' ')
echo "overlay frames: $got of $N"
if [ "$fail" -ne 0 ] || [ "$got" -eq 0 ] || [ "$got" -ne "$N" ]; then
  echo "overlay render failed: wrote $got frame(s), expected $N. Chrome output is in $PROJ/work/ov-worker-*.log" >&2
  if [ "$fail" -eq 0 ]; then
    for i in "${!pids[@]}"; do [ -s "$PROJ/work/ov-worker-$i.log" ] && cat "$PROJ/work/ov-worker-$i.log" >&2; done
  fi
  exit 1
fi
set +e
$PY "$SK/scripts/composite.py" "$PROJ" render "$OUT/$SLUG.mov" 2>&1 | grep -E "^(done|frame)"
py_status=${PIPESTATUS[0]}
set -e
if [ "$py_status" -ne 0 ]; then echo "composite failed (exit $py_status)" >&2; exit "$py_status"; fi
$FF -v error -y -i "$OUT/$SLUG.mov" -c:v libx264 -crf 14 -preset slow -pix_fmt yuv420p -c:a aac -b:a 256k -movflags +faststart "$PROJ/out/$SLUG.mp4"
$FF -v error -y -i "$PROJ/out/$SLUG.mp4" -vf "fps=2,scale=180:320,tile=17x6" -frames:v 1 "$PROJ/work/sheets/qa.jpg"
echo "master $OUT/$SLUG.mov"; echo "upload $PROJ/out/$SLUG.mp4"; echo "qa $PROJ/work/sheets/qa.jpg"
