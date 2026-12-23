"""build_overlay.py <proj>: template + <proj>/graphics.js + caption words -> <proj>/work/overlay.html"""
import sys, os, json, re, difflib
from urllib.parse import quote
from common import load_plan, preset, TEMPLATES, FONTS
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
if PL.LOOK == "light":
    norm = lambda s: re.sub(r"[^a-z0-9']", "", s.lower().replace("\u2019", "'"))
    if PL.CAPTIONS.strip():                             # written by hand: | between captions, *word* in the accent colour
        chunks = [c.strip() for c in PL.CAPTIONS.replace("\n", "|").split("|") if c.strip()]
    else:                                               # automatic: up to three words, never across a pause or a full stop
        chunks, cur = [], []
        for i, (a, e, w) in enumerate(words):
            cur.append(w); gap = i + 1 < len(words) and words[i + 1][0] - ws[i]["end"] > .35
            if len(cur) == 3 or len(" ".join(cur)) > 16 or gap or w[-1:] in ".?!,": chunks.append(" ".join(cur)); cur = []
        if cur: chunks.append(" ".join(cur))
    said, want = [norm(w[2]) for w in words], [(i, norm(x)) for i, c in enumerate(chunks) for x in c.split()]
    at = [None] * len(want)
    for tag, i, j, k, l in difflib.SequenceMatcher(None, said, [x for _, x in want], False).get_opcodes():
        if tag == "equal":
            for q in range(j - i): at[k + q] = (words[i + q][0], float(ws[i + q]["end"]))
        else: print("captions differ from the audio: heard", said[i:j], "written", [x for _, x in want[k:l]])
    caps = []
    for i, c in enumerate(chunks):
        t = [at[q] for q, (z, _) in enumerate(want) if z == i and at[q]]
        if not t: sys.exit(f"caption {c!r}: none of its words were found in the audio, so it can't be timed")
        caps.append([t[0][0], t[-1][1], c])
    for a, b in zip(caps, caps[1:]): a[1] = b[0] if b[0] - a[1] < .5 else a[1] + .25
    caps[-1][1] += .4; caps[0][0] = 0.0 if caps[0][0] < .45 else caps[0][0]
    for a, e, c in caps:
        if e - a < .2: print(f"caption {c!r} is on screen only {e - a:.2f} s: join it to its neighbour")
    json.dump(caps, open(os.path.join(proj, "work", "captions.json"), "w")); data["captions"] = caps; data["morphs"] = PL.MORPHS
html = open(TEMPLATES[PL.LOOK]).read().replace("FONTS/", "file://" + quote(FONTS) + "/")
CF = preset(PL)
html = html.replace("ACCENT_COLOUR", CF["accent"]).replace("INK_COLOUR", CF.get("ink", "#17181A"))
html = html.replace("/*GRAPHICS*/", open(os.path.join(proj, "graphics.js")).read()).replace("/*DATA*/", json.dumps(data))
open(os.path.join(proj, "work", "overlay.html"), "w").write(html)
print(len(words), "words ->", os.path.join(proj, "work", "overlay.html"))
