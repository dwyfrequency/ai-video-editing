"""new_project.py <video> <project folder> [dark|light]: makes the project with a plan.py skeleton (source, fps, frame count) and an empty graphics.js."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import probe
src, proj = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
look = sys.argv[3] if len(sys.argv) > 3 else "dark"
assert look in ("dark", "light"), "look must be dark or light"
w, h, fps, n = probe(src)
assert w > 0, f"cannot read {src}"
os.makedirs(os.path.join(proj, "assets"), exist_ok=True); os.makedirs(os.path.join(proj, "work"), exist_ok=True)
dur = n / fps
if not os.path.exists(os.path.join(proj, "plan.py")):
    open(os.path.join(proj, "plan.py"), "w").write(f'''"""Clip plan (see SKILL.md, step 3). Times in seconds of the source."""
LOOK = {look!r}
SRC = {src!r}
FPS = {round(fps, 3)}
N = {n}                       # frames ({dur:.2f} s), {w}x{h}

# (start, end, "B" board | "C" close-up). Cover 0 to {dur:.2f} with no gaps. A cut every 3-4 s at most.
SEGS = [
    (0.00, {dur:.2f}, "B"),
]

# Serif captions on close-ups instead of single words: (start, end, "text")
PHRASES = []

# Close-up zooms: {{close-up start: (opening scale, [(time, duration, target scale), ...])}}. 1.0 = standard close-up.
ZOOMS = {{}}

CENSOR = {{"shit": "sh*t", "fucking": "f*cking", "fuck": "f*ck"}}
WORD_FIXES = []               # [(heard, t0, t1, shown)] for words Whisper gets wrong
''' + ('''
# Light look only. Captions: | or a new line between captions, *word* in the accent colour. Empty = automatic, no colour.
CAPTIONS = """
"""
# MORPHS = [3.0]              # segment starts where the card grows or shrinks; the rest are hard cuts. Default: two in three.
''' if look == "light" else ""))
if not os.path.exists(os.path.join(proj, "graphics.js")):
    open(os.path.join(proj, "graphics.js"), "w").write("// scenes for this clip (see reference/graphics-api.md). Images: ../assets/<file>\n")
print(f"{proj}: {w}x{h}, {fps:.3f} fps, {n} frames, {dur:.2f} s")
