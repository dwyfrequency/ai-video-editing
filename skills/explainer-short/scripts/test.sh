#!/bin/bash
if [ -z "${HEAVY_HELD:-}" ]; then   # one heavy job at a time (engine/heavy.py)
  h="$(cd "$(dirname "$0")" && pwd -P)"; while [ "$h" != / ] && [ ! -f "$h/engine/heavy.py" ]; do h="$(dirname "$h")"; done
  [ -f "$h/engine/heavy.py" ] || { echo "engine/heavy.py not found: git pull the repo" >&2; exit 1; }
  exec python3 "$h/engine/heavy.py" run -- bash "$0" "$@"
fi
# test.sh <proj> <sheet name> <frames...>: finished frames for a few frame numbers -> <proj>/work/test/<name>.jpg (7 per row)
set -eu
SK="$(cd "$(dirname "$0")/.." && pwd)"; PROJ="$(cd "$1" && pwd)"; NAME=$2; shift 2; PY="$SK/.venv/bin/python"
mkdir -p "$PROJ/work/test"
$PY "$SK/scripts/build_overlay.py" "$PROJ"
mkdir -p "$PROJ/work/caps"; node "$SK/scripts/render_overlay.js" "$PROJ/work/overlay.html" "$PROJ/work/caps" caps
fail=0
batch() {   # up to four Chromes at a time, about 1 GB each
  local f pids=() frames=("$@") i=0
  for f in "$@"; do
    rm -f "$PROJ/work/test/o$(printf %05d "$f").png" "$PROJ/work/test/s$(printf %05d "$f")"_*.png
    node "$SK/scripts/render_overlay.js" "$PROJ/work/overlay.html" "$PROJ/work/test" "$f" $((f + 1)) >"$PROJ/work/test/ov-$f.log" 2>&1 &
    pids+=($!)
  done
  for f in "${pids[@]}"; do
    if ! wait "$f"; then echo "overlay frame ${frames[$i]} failed:" >&2; cat "$PROJ/work/test/ov-${frames[$i]}.log" >&2; fail=1; fi
    i=$((i + 1))
  done
}
all=("$@")
for ((n = 0; n < ${#all[@]}; n += 4)); do batch "${all[@]:n:4}"; done
got=0
for f in "$@"; do
  if [ -f "$PROJ/work/test/o$(printf %05d "$f").png" ]; then got=$((got + 1))
  else
    echo "missing overlay frame o$(printf %05d "$f").png" >&2
    [ -s "$PROJ/work/test/ov-$f.log" ] && cat "$PROJ/work/test/ov-$f.log" >&2
    fail=1
  fi
done
if [ "$fail" -ne 0 ] || [ "$got" -eq 0 ]; then
  echo "overlay render failed: wrote $got of $# frame(s)" >&2
  exit 1
fi
set +e
$PY "$SK/scripts/composite.py" "$PROJ" test "$@" 2>&1 | grep -c "^test" >/dev/null
py_status=${PIPESTATUS[0]}
set -e
if [ "$py_status" -ne 0 ]; then echo "composite failed (exit $py_status)" >&2; exit "$py_status"; fi
$PY - "$PROJ/work/test" "$NAME" "$@" <<'PY'
import cv2, numpy as np, sys
d, name = sys.argv[1], sys.argv[2]; fs = [int(x) for x in sys.argv[3:]]; fs += [-1] * (-len(fs) % 7)
ims = [cv2.resize(cv2.imread(f'{d}/c{f:05d}.jpg'), (360, 640)) if f >= 0 else np.zeros((640, 360, 3), np.uint8) for f in fs]
cv2.imwrite(f'{d}/{name}.jpg', np.vstack([np.hstack(ims[i:i + 7]) for i in range(0, len(ims), 7)]))
PY
echo "$PROJ/work/test/$NAME.jpg"
