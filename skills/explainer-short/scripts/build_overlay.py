"""build_overlay.py <proj>: template + <proj>/graphics.js + caption words -> <proj>/work/overlay.html"""
import sys, os, json, re
from urllib.parse import quote
from common import load_plan, preset, TEMPLATE, FONTS
proj = os.path.abspath(sys.argv[1]); PL = load_plan(proj)
r = json.load(open(os.path.join(proj, "work", "transcript.json")))
ws = [w for s in r["segments"] for w in s["words"]]
words = []
for i, w in enumerate(ws):
    txt = w["word"].strip(); a = float(w["start"]); e = float(w["end"])
    core = re.sub(r"[^\w']", "", txt).lower()
    if core in PL.CENSOR: txt = txt.lower().replace(core, PL.CENSOR[core])
    for heard, t0, t1, shown in PL.WORD_FIXES:          # words Whisper mishears: (heard, t0, t1, shown)
        if core == heard and t0 <= a < t1: txt = shown
    nxt = float(ws[i + 1]["start"]) if i + 1 < len(ws) else e + .4
    words.append([round(a, 3), round(nxt if nxt - e < .5 else e + .25, 3), txt])
data = {"fps": PL.FPS, "segs": PL.SEGS, "phrases": PL.PHRASES, "words": words}
html = open(TEMPLATE).read().replace("FONTS/", "file://" + quote(FONTS) + "/")
html = html.replace("ACCENT_COLOUR", preset()["accent"])
html = html.replace("/*GRAPHICS*/", open(os.path.join(proj, "graphics.js")).read()).replace("/*DATA*/", json.dumps(data))
open(os.path.join(proj, "work", "overlay.html"), "w").write(html)
print(len(words), "words ->", os.path.join(proj, "work", "overlay.html"))
