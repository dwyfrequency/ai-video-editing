#!/usr/bin/env python3
"""Evidence pack for the video reviewer (skills/video-review): everything a reviewer needs to judge a finished
vertical video against a rulebook (skills/video-review/rules.md) without guessing. Thresholds come from a profile; copy default.json to
make one per account or client.

usage: review.py <video> [--profile default] [--words words.json] [--out dir] [--fast] [--no-split]

Writes <out> (default: <video dir>/review-<stem>/):
  sheets/NNN.jpg  every frame worth watching (0.5 s apart for the first 10 s, 1 s after, plus just after every cut or
                  punch-in, plus the end), 6 x 4 per sheet, safe lines drawn, the words being spoken under each tile.
                  "Does the picture match the line?" is answered here.
  crops.jpg       4 moments x [full | 4:5 home feed | 3:4 profile grid | Reels feed with ~9% off each side],
                  each at its true aspect (never stretched)
  start.jpg       the first second, frame by frame (clean start, cover frame)
  end.jpg         the last 1.5 s (clipped last word, black tail, turn-away)
  words.txt       the render's transcript with timestamps
  ocr.json        every piece of on-screen text Apple Vision read, with its box (fractions of the frame)
  report.json     specs, pacing, loudness, music under the voice, text in the unsafe zones, text over the face,
                  title timing, numbers on screen vs said, possible typos, income figures, tilt, colour,
                  black/frozen, and auto_flags (block / fix / check, sorted)

Lines on every tile: red = 11% side margins and the top margin; orange = where the Reels caption/UI area can start;
cyan = the hard bottom UI line; dashed cyan = the like/comment/share column. Everything important stays inside.
Every threshold lives in engine/review_profiles/<profile>.json.
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[1]
PY = REPO / ".venv/bin/python"
VISION = REPO / "engine/vision_scan"
DEMUCS = Path(os.environ.get("VOICE_ISO", Path.home() / ".cache/voice-iso")) / "dm/bin/demucs"
DICT = Path("/usr/share/dict/words")
W, H = 1080, 1920


def run(cmd, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, stdin=subprocess.DEVNULL, **kw)


def load_profile(name):
    p = REPO / "engine/review_profiles" / f"{name}.json"
    if not p.exists():
        sys.exit(f"no profile {name}: choose from {[x.stem for x in p.parent.glob('*.json')]}")
    return json.loads(p.read_text())


# ---------------------------------------------------------------- specs
def probe(v):
    j = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", v]).stdout)
    vs = next(s for s in j["streams"] if s["codec_type"] == "video")
    au = [s for s in j["streams"] if s["codec_type"] == "audio"]
    num, den = (vs.get("avg_frame_rate") or "0/1").split("/")
    w, h = int(vs["width"]), int(vs["height"])
    rot = 0
    for sd in vs.get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) == 90:
        w, h = h, w
    return {"width": w, "height": h, "fps": round(float(num) / float(den), 3) if float(den) else 0,
            "duration": float(j["format"]["duration"]), "audio": bool(au),
            "audio_channels": au[0].get("channels") if au else 0, "vcodec": vs.get("codec_name"),
            "bitrate_kbps": int(j["format"].get("bit_rate", 0)) // 1000}


# ---------------------------------------------------------------- visual changes: cuts + punch-ins + graphic pops
def ffmpeg_scenes(v, total):
    r = run(["ffmpeg", "-v", "info", "-i", v, "-vf", "select='gt(scene,0.22)',showinfo", "-an", "-f", "null", "-"])
    return [round(float(m), 2) for m in re.findall(r"pts_time:([\d.]+)", r.stderr) if 0.15 < float(m) < total - 0.15]


def proxy_changes(v, fps_sample=10):
    """10 fps 96x170 proxy: HSV-histogram distance = hard cut, local diff spike = punch-in / graphic pop / b-roll swap."""
    import cv2
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(v), "-vf", f"fps={fps_sample},scale=96:170",
                             "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    w, h = 96, 170
    hists, diffs, cellmax, prev = [], [], [], None
    while True:
        buf = proc.stdout.read(w * h * 3)
        if len(buf) < w * h * 3:
            break
        f = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        hist = cv2.calcHist([cv2.cvtColor(f, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 8], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
        if prev is not None:
            hists.append(cv2.compareHist(prev[0], hist, cv2.HISTCMP_BHATTACHARYYA))
            d = np.abs(g - prev[1])
            cells = d[: h // 8 * 8, : w // 8 * 8].reshape(8, h // 8, 8, w // 8).mean(axis=(1, 3))
            diffs.append(float(d.mean()))
            cellmax.append(float(cells.max()))
        prev = (hist, g)
    proc.wait()
    out = []
    if not diffs:
        return out
    hists, diffs, cellmax = np.array(hists), np.array(diffs), np.array(cellmax)
    cmed = np.median(cellmax) + 1e-6
    med = np.median(diffs) + 1e-6
    for i in range(len(diffs)):
        t = (i + 1) / fps_sample
        lo, hi = max(0, i - 5), min(len(diffs), i + 6)
        kind = None
        if hists[i] > 0.45:
            kind = "cut"
        elif diffs[i] > max(12, 4 * np.median(diffs[lo:hi]), 3 * med) and diffs[i] == diffs[lo:hi].max():
            kind = "change"
        elif cellmax[i] > max(45, 2.5 * np.median(cellmax[lo:hi]), 2.5 * cmed) and cellmax[i] == cellmax[lo:hi].max():
            kind = "change"          # one part of the frame swapped: an overlay picture, a list item, a graphic
        if kind:
            out.append((round(t, 2), kind))
    return out


def visual_changes(v, total):
    """Union of ffmpeg's scene detector (catches jump cuts inside one shot) and the proxy (punch-ins, pops)."""
    pts = sorted([(t, "cut") for t in ffmpeg_scenes(v, total)] + proxy_changes(v))
    merged = []
    for t, k in pts:
        if merged and t - merged[-1][0] < 0.3:
            if k == "cut":
                merged[-1] = (merged[-1][0], "cut")
            continue
        merged.append((t, k))
    return merged


def pacing(changes, dur, P):
    ts = [0.0] + [c[0] for c in changes] + [dur]
    gaps = [(round(ts[i], 2), round(ts[i + 1] - ts[i], 2)) for i in range(len(ts) - 1)]
    first10 = [g for g in gaps if g[0] < 10]
    after = [g for g in gaps if g[0] >= 10]
    holds = []
    for start, g in gaps:
        lim = P["first10_cut_gap"] if start < 10 else P["after_cut_gap"]
        if (lim and g > lim * 1.4) or (P["max_hold"] and g > P["max_hold"]):
            holds.append({"t": start, "held_s": g, "limit_s": lim or P["max_hold"]})
    rate = lambda gs: round(len(gs) / max(1e-6, sum(g for _, g in gs)), 2) if gs else None
    stall = None
    if rate(first10) and rate(after) and rate(first10) > 2.2 * rate(after):
        stall = f"fast open ({rate(first10)} changes/s) then stalls ({rate(after)} changes/s)"
    return {"changes": len(changes), "hard_cuts": sum(1 for c in changes if c[1] == "cut"),
            "changes_first10": sum(1 for c in changes if c[0] < 10),
            "avg_gap_first10": round(float(np.mean([g for _, g in first10])), 2) if first10 else None,
            "avg_gap_after10": round(float(np.mean([g for _, g in after])), 2) if after else None,
            "longest_hold": max(gaps, key=lambda g: g[1]) if gaps else None,
            "holds_over_limit": holds, "fast_open_then_stall": stall}


# ---------------------------------------------------------------- audio
def ebur(path):
    """integrated LUFS, true peak, and momentary (400 ms) loudness samples, so the hook's first seconds are covered"""
    r = run(["ffmpeg", "-nostats", "-v", "verbose", "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    m = [(float(a), float(b)) for a, b in re.findall(r"t:\s*([\d.]+)\s+TARGET.*?M:\s*(-?[\d.]+)", r.stderr)]
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    p = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r.stderr)
    return (float(i[-1]) if i else None), (float(p[-1]) if p else None), m


def per_half_second(samples, dur):
    """energy-mean momentary loudness per 0.5 s bin"""
    out = []
    for k in range(int(math.ceil(dur * 2))):
        vals = [x for t, x in samples if k / 2 <= t < (k + 1) / 2 and x > -70]
        out.append(round(10 * math.log10(np.mean([10 ** (x / 10) for x in vals])), 1) if vals else None)
    return out


def voice_gap_method(v, words):
    """fallback without Demucs: voice level minus the level in gaps > 0.3 s between words (None on tight edits)"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(v), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    db = lambda seg: float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9))
    if not words:
        return None
    speech = np.concatenate([x[int(w["s"] * 16000):int(w["e"] * 16000)] for w in words])
    gaps = [x[int((a["e"] + 0.08) * 16000):int((b["s"] - 0.05) * 16000)] for a, b in zip(words, words[1:]) if b["s"] - a["e"] > 0.3]
    gap = np.concatenate(gaps) if gaps else np.array([], np.float32)
    return round(db(speech) - db(gap), 1) if len(gap) > 16000 else None


def music_split(v, words, dur, work, P):
    if not DEMUCS.exists():
        return {"method": "gaps between words (Demucs missing)", "voice_minus_music_median": voice_gap_method(v, words)}
    wav = work / "audio.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", v, "-ac", "2", "-ar", "44100", wav])
    r = run([DEMUCS, "--two-stems", "vocals", "-o", work / "demucs", wav])
    voc = next((p for p in (work / "demucs").rglob("vocals.wav")), None)
    if not voc:
        return {"method": "gaps between words (Demucs failed)", "error": r.stderr[-300:],
                "voice_minus_music_median": voice_gap_method(v, words)}
    vb = per_half_second(ebur(voc)[2], dur)
    mb = per_half_second(ebur(voc.parent / "no_vocals.wav")[2], dur)
    spoken = lambda k: any(w["s"] < (k + 1) / 2 and w["e"] > k / 2 for w in words)
    d = [(k / 2, round(vb[k] - mb[k], 1)) for k in range(min(len(vb), len(mb)))
         if spoken(k) and vb[k] is not None and mb[k] is not None and mb[k] > -50]
    present = sum(1 for x in mb if x is not None and x > -45) / max(1, len(mb))
    mvals = [x for x in mb if x is not None]
    open_db = [x for x in mb[:4] if x is not None]
    quiet_open = bool(mvals and open_db and np.median(open_db) < np.median(mvals) - 6)
    return {"method": "Demucs voice/music split, 0.5 s bins while someone is talking",
            "music_opens_quiet": quiet_open,
            "music_first_2s_vs_median_db": round(float(np.median(open_db) - np.median(mvals)), 1) if mvals and open_db else None,
            "music_present_share": round(present, 2),
            "voice_minus_music_median": round(float(np.median([g for _, g in d])), 1) if d else None,
            "voice_minus_music_min": min(d, key=lambda g: g[1]) if d else None,
            "too_loud_at": [t for t, g in d if g < P["music_under_voice_min"]]}


# ---------------------------------------------------------------- transcript
def transcribe(v, out):
    wj = out / f"{v.stem}.words.json"
    if not wj.exists():
        r = run([PY, REPO / "engine/transcribe.py", v, "--out", out])
        if r.returncode:
            sys.exit(r.stderr[-2000:])
    return json.loads(wj.read_text())


def repeats_early(words, window=10.0):
    early = [re.sub(r"[^a-z0-9$%']", "", w["w"].lower()) for w in words if w["s"] < window]
    early = [w for w in early if w]
    stop = {"the", "a", "to", "and", "of", "i", "you", "is", "it", "that", "in", "my", "your", "we", "this"}
    found = {}
    for n in (4, 3, 2):
        for i in range(len(early) - n + 1):
            g = tuple(early[i:i + n])
            if all(x in stop for x in g):
                continue
            c = sum(1 for j in range(len(early) - n + 1) if tuple(early[j:j + n]) == g)
            if c > 1 and not any(set(g) <= set(k) for k in found):
                found[g] = c
    return [{"phrase": " ".join(k), "times": c} for k, c in found.items()]


# ---------------------------------------------------------------- on-screen text + faces (Apple Vision)
def vision(v, every):
    tool = VISION
    if not tool.exists() or tool.stat().st_mtime < tool.with_suffix(".swift").stat().st_mtime:
        run(["swiftc", "-O", tool.with_suffix(".swift"), "-o", tool])
    if not tool.exists():
        return None
    r = run([tool, v, str(every), "1"])
    return [json.loads(x) for x in r.stdout.splitlines() if x.strip().startswith("{")]


def text_layout(samples, w, h, P):
    side, top = P["safe_side"] * w, P["safe_top"] * h
    hard, soft, right = P["ui_bottom_hard"] * h, P["ui_bottom_soft"] * h, (1 - P["safe_right_ui"]) * w
    issues, timeline, face_hits = [], [], []
    for s in samples:
        faces = s.get("faces", [])
        for t in s.get("text", []) or []:
            x, y, bw, bh = t["b"]
            txt = t["s"].strip()
            if len(txt) < 2 or t.get("c", 1) < 0.4:
                continue
            where = []
            if x < side - 2:
                where.append(f"left margin ({x / w:.0%} in, needs {P['safe_side']:.0%})")
            if x + bw > w - side + 2:
                where.append(f"right margin ({(w - x - bw) / w:.0%} in, needs {P['safe_side']:.0%})")
            if y < top - 2:
                where.append(f"top margin (starts {y / h:.0%} down, needs {P['safe_top']:.0%})")
            if y + bh > hard:
                where.append(f"bottom UI zone (ends {(y + bh) / h:.0%} down, hard line {P['ui_bottom_hard']:.0%})")
            elif x + bw > right and y + bh > soft:
                where.append("like/comment/share column")
            for fx, fy, fw, fh in faces:
                if fw < w * 0.08:                       # ignore tiny background faces
                    continue
                mouth = (fx + fw * 0.2, fy + fh * 0.6, fx + fw * 0.8, fy + fh * 1.02)
                eyes = (fx + fw * 0.1, fy + fh * 0.2, fx + fw * 0.9, fy + fh * 0.5)
                hit = next((n for n, (x0, y0, x1, y1) in (("mouth", mouth), ("eyes", eyes))
                            if x < x1 and x + bw > x0 and y < y1 and y + bh > y0), None)
                if hit:
                    face_hits.append({"t": s["t"], "text": txt, "covers": hit})
                    break
            timeline.append({"t": s["t"], "text": txt, "box": [round(x / w, 3), round(y / h, 3), round(bw / w, 3), round(bh / h, 3)],
                             "height_px": round(bh * H / h)})
            if where:
                issues.append({"t": s["t"], "text": txt, "where": where})
    return issues, timeline, face_hits


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def is_caption(text, t, words):
    """captions are the words being spoken at that moment; a title mostly isn't"""
    toks = [norm(x) for x in text.split() if norm(x)]
    if not toks:
        return False
    near = {norm(w["w"]) for w in words if abs(w["s"] - t) <= 2.0}
    return sum(1 for x in toks if x in near) / len(toks) >= 0.7


def title_window(timeline, dur, words):
    """Title = text on screen within the first 1.5 s that stays unchanged for 1.5 s+ and isn't the words being said
    right then. Captions drop out (they change and match the speech), so a forehead caption is never taken for a
    title (the old 'biggest text' bug)."""
    by = {}
    for x in timeline:
        by.setdefault(norm(x["text"]), []).append(x)
    cands = []
    for k, xs in by.items():
        ts = sorted({x["t"] for x in xs})
        if not k or ts[0] > 1.5 or len(k) < 3:
            continue
        end = ts[0]
        for t in ts:
            if t - end <= 1.01:
                end = t
        if end - ts[0] >= 1.5 and not (end - ts[0] < 2.5 and is_caption(xs[0]["text"], ts[0], words)):
            cands.append((ts[0], end, xs[0]))
    if not cands:
        return {"present": False, "note": "no text that holds 1.5 s+ in the first 1.5 s: no title, or it comes in late"}
    first, last = min(c[0] for c in cands), max(c[1] for c in cands)
    lines = sorted(cands, key=lambda c: c[2]["box"][1])
    return {"present": True, "lines": [c[2]["text"] for c in lines], "first_s": first, "last_s": last,
            "on_screen_s": round(last - first + 0.5, 1),
            "top_pct": round(min(c[2]["box"][1] for c in lines) * 100, 1),
            "bottom_pct": round(max(c[2]["box"][1] + c[2]["box"][3] for c in lines) * 100, 1),
            "width_pct": round(max(c[2]["box"][2] for c in lines) * 100, 1),
            "line_height_px": max(c[2]["height_px"] for c in lines),
            "stays_to_end": last >= dur - 1.5}


NUM = re.compile(r"\$?\d[\d,.]*\s*(?:k|m|mm|million|thousand|%|x)?", re.I)
WORDNUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}


def num_value(s):
    m = re.match(r"([\d.]+)\s*(k|m|mm|million|thousand|%|x)?", s.lower().replace(",", "").replace("$", "").strip())
    if not m:
        return None
    try:
        val = float(m.group(1))
    except ValueError:
        return None
    return val * {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "million": 1e6}.get(m.group(2) or "", 1)


def numbers_check(timeline, words):
    """numbers on screen that nobody says within +-4 s (e.g. a card reading $4,000 while the speaker says 7,000)"""
    spoken = []
    for i, w in enumerate(words):
        tok = w["w"].lower().strip(".,!?")
        val = num_value(tok) if re.match(r"\$?\d", tok) else WORDNUM.get(tok)
        if val is None:
            continue
        nxt = words[i + 1]["w"].lower().strip(".,!?") if i + 1 < len(words) else ""
        val *= 1e3 if nxt in ("thousand", "k", "grand") else 1e6 if nxt in ("million", "mil") else 1
        spoken.append((w["s"], val))
    seen, out = set(), []
    for x in timeline:
        for m in NUM.findall(x["text"]):
            val = num_value(m)
            if val is None or val < 2 or (val < 100 and not re.search(r"[%$kK]", m)):
                continue
            key = (round(x["t"]), m.strip())
            if key in seen:
                continue
            seen.add(key)
            near = [n for t, n in spoken if abs(t - x["t"]) <= 4 and 0.1 <= n / val <= 10]
            if near and not any(abs(n - val) <= 0.02 * max(n, val) for n in near):
                out.append({"t": x["t"], "on_screen": m.strip(), "said_nearby": sorted(set(near))[:4], "text": x["text"]})
    return out[:30]


_DICT = None


def typo_check(timeline, words):
    """on-screen words that aren't English, aren't said, and aren't a Capitalised name: possible typos ('taient')"""
    global _DICT
    if _DICT is None:
        _DICT = {x.strip().lower() for x in DICT.read_text().splitlines()} if DICT.exists() else set()
    if not _DICT:
        return None
    said = {re.sub(r"[^a-z]", "", w["w"].lower()) for w in words}
    out, seen = [], set()
    # a word must be read the same way in 2+ samples: one-off OCR slips ("ofcrazy" for "of crazy") drop out
    from collections import Counter
    counts = Counter(t.lower() for x in timeline for t in set(re.findall(r"[A-Za-z][A-Za-z'’-]{3,}", x["text"])))
    for x in timeline:
        allw = re.findall(r"[A-Za-z]+", x["text"])
        if len(allw) < 2 or sum(1 for t in allw if t.lower() in _DICT or len(t) < 3) / len(allw) < 0.6:
            continue
        for tok in re.findall(r"[A-Za-z][A-Za-z'’-]{3,}", x["text"]):
            low = tok.lower().replace("’", "'").strip("'-")
            base = re.sub(r"('s|s|es|ed|ing|ly|er)$", "", low)
            stem = re.split(r"'", low)[0]                 # you've, don't, bob's -> you, don, bob
            if (counts[tok.lower()] < 2 or low in _DICT or base in _DICT or low in said or low in seen or "'" in low and (stem in _DICT or stem + "t" in _DICT
                    or stem in ("don", "won", "can", "isn", "aren", "doesn", "didn", "wouldn", "couldn", "shouldn"))
                    or (tok[0].isupper() and tok[1:].islower())):
                continue
            seen.add(low)
            out.append({"t": x["t"], "word": tok, "text": x["text"]})
    return out[:40]


INCOME = re.compile(r"\$\s?\d[\d,.]*\s*(k|m|mm|million)?\s*(/|per|a)\s*(mo|month|yr|year|day|week)\b"
                    r"|\$\s?\d[\d,.]*\s*(k|m)\s*(month|mo)\b", re.I)


# ---------------------------------------------------------------- frames: tilt, colour, sheets
def grab(v, t, path, width=W):
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", v, "-frames:v", "1", "-q:v", "3",
         "-vf", f"scale={width}:-2", path])
    return path if Path(path).exists() else None


def tilt_and_colour(paths):
    import cv2
    tilts, warm, dark, blown = [], [], [], []
    for t, p in paths:
        img = cv2.imread(str(p))
        if img is None:
            continue
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lines = cv2.HoughLinesP(cv2.Canny(g, 60, 160), 1, np.pi / 360, 80, minLineLength=img.shape[1] // 4, maxLineGap=8)
        devs = []
        for ln in (lines if lines is not None else []):
            x1, y1, x2, y2 = ln[0]
            a = math.degrees(math.atan2(y2 - y1, x2 - x1))
            devs += [a - r for r in (0, 90, -90, 180, -180) if abs(a - r) < 8]
        if len(devs) >= 3:
            tilts.append((t, round(float(np.median(devs)), 2)))
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
        L, A, B = lab[..., 0], lab[..., 1] - 128, lab[..., 2] - 128
        neutral = (np.abs(A) < 20) & (L > 60)
        if neutral.mean() > 0.05:
            warm.append((t, round(float(B[neutral].mean()), 1)))
        dark.append((t, round(float((L < 15).mean()), 3)))
        blown.append((t, round(float((L > 250).mean()), 3)))
    return tilts, warm, dark, blown


def font(z):
    for p in (Path.home() / "Library/Fonts/SFPRODISPLAYREGULAR.OTF", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(str(p), z)
        except OSError:
            pass
    return ImageFont.load_default()


def guides(im, P):
    d = ImageDraw.Draw(im)
    w, h = im.size
    lw = max(2, w // 270)
    for x in (P["safe_side"] * w, w - P["safe_side"] * w):
        d.line([(x, 0), (x, h)], fill=(255, 0, 0), width=lw)
    d.line([(0, P["safe_top"] * h), (w, P["safe_top"] * h)], fill=(255, 0, 0), width=lw)
    d.line([(0, P["ui_bottom_soft"] * h), (w, P["ui_bottom_soft"] * h)], fill=(255, 140, 0), width=lw)
    d.line([(0, P["ui_bottom_hard"] * h), (w, P["ui_bottom_hard"] * h)], fill=(0, 230, 255), width=lw)
    rx = (1 - P["safe_right_ui"]) * w
    for y in range(int(h * 0.5), int(P["ui_bottom_hard"] * h), 6 * lw):
        d.line([(rx, y), (rx, y + 3 * lw)], fill=(0, 230, 255), width=lw)
    return im


def tile(im, label, words, tw=300):
    th = int(tw * im.height / im.width)
    out = Image.new("RGB", (tw, th + 86), "black")
    out.paste(im.resize((tw, th)), (0, 0))
    d = ImageDraw.Draw(out)
    d.text((4, th + 2), label, font=font(17), fill=(255, 210, 0))
    ln, y = "", th + 24
    for w_ in words.split():
        if d.textlength(ln + " " + w_, font=font(16)) > tw - 8:
            d.text((4, y), ln.strip(), font=font(16), fill="white")
            y, ln = y + 19, ""
            if y > th + 70:
                break
        ln += " " + w_
    if y <= th + 70:
        d.text((4, y), ln.strip(), font=font(16), fill="white")
    return out


def grid(tiles, cols, path):
    if not tiles:
        return None
    tw, th = tiles[0].width, max(t.height for t in tiles)
    g = Image.new("RGB", (cols * tw, -(-len(tiles) // cols) * th), "black")
    for k, t in enumerate(tiles):
        g.paste(t, ((k % cols) * tw, (k // cols) * th))
    g.save(path, quality=86)
    return str(path)


def fit(im, box_w=300, box_h=533):
    """scale an image of any aspect into a 9:16 box without stretching it (the old crops.jpg stretched faces)"""
    s = min(box_w / im.width, box_h / im.height)
    small = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))))
    canvas = Image.new("RGB", (box_w, box_h), (24, 24, 24))
    canvas.paste(small, ((box_w - small.width) // 2, (box_h - small.height) // 2))
    return canvas


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--profile", default="default", help="a name from engine/review_profiles/*.json")
    ap.add_argument("--words", help="words.json the edit kept (source timeline); default: transcribe the render")
    ap.add_argument("--out")
    ap.add_argument("--fast", action="store_true", help="read on-screen text every 1 s instead of 0.5 s")
    ap.add_argument("--no-split", action="store_true", help="skip the Demucs music/voice split")
    a = ap.parse_args()
    P = load_profile(a.profile)
    v = Path(a.video).expanduser().resolve()
    out = Path(a.out).expanduser() if a.out else v.parent / f"review-{v.stem}"
    (out / "f").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="review_"))
    spec = probe(v)
    dur, vw, vh = spec["duration"], spec["width"], spec["height"]
    rep = {"video": str(v), "profile": P["name"], "rules": P["rules"], "spec": spec, "thresholds": P}
    flags = []

    def flag(kind, msg, t=None, sev="check"):
        flags.append({"kind": kind, "t": None if t is None else round(float(t), 2), "severity": sev, "msg": msg})

    if (vw, vh) != (W, H):
        flag("spec", f"{vw}x{vh}, expected 1080x1920" + (" (not 9:16)" if abs(vw / vh - 9 / 16) > 0.01 else ""), sev="fix")
    if not spec["audio"]:
        flag("spec", "no audio stream", sev="block")
    if spec["fps"] and spec["fps"] < 24:
        flag("spec", f"{spec['fps']} fps", sev="fix")

    # words
    words = json.loads(Path(a.words).expanduser().read_text()) if a.words else transcribe(v, out)
    said = lambda t0, t1: " ".join(w["w"] for w in words if w["e"] > t0 and w["s"] < t1)
    (out / "words.txt").write_text("\n".join(f"{w['s']:7.2f}  {w['w']}" for w in words))
    rep["repeats_first_10s"] = repeats_early(words)
    if words:
        rep["lead_in_s"], rep["tail_after_last_word_s"] = round(words[0]["s"], 2), round(dur - words[-1]["e"], 2)
        rep["last_words"] = said(words[-1]["s"] - 2, dur)
        if words[0]["s"] > 0.45:
            flag("start", f"dead lead-in: first word at {words[0]['s']:.2f} s", 0, "fix")
        if dur - words[-1]["e"] > 1.2:
            flag("end", f"{dur - words[-1]['e']:.1f} s after the last word: dead tail or end card?", words[-1]["e"])

    # pacing
    ch = visual_changes(v, dur)
    rep["visual_changes"] = ch
    rep["pacing"] = pc = pacing(ch, dur, P)
    if P["min_changes_first10"] and dur > 10 and pc["changes_first10"] < P["min_changes_first10"]:
        flag("pacing", f"only {pc['changes_first10']} visual changes in the first 10 s (needs {P['min_changes_first10']}+)", 0, "fix")
    for hd in pc["holds_over_limit"]:
        flag("pacing", f"same picture held {hd['held_s']} s (limit ~{hd['limit_s']} s)", hd["t"],
             "fix" if P["first10_cut_gap"] else "check")
    if pc["fast_open_then_stall"]:
        flag("pacing", pc["fast_open_then_stall"], 10)

    # audio
    if spec["audio"]:
        I, peak, mom = ebur(v)
        bins = per_half_second(mom, dur)
        jumps = [{"t": k / 2, "from": bins[k - 1], "to": bins[k]} for k in range(1, len(bins))
                 if bins[k] is not None and bins[k - 1] is not None and min(bins[k], bins[k - 1]) > -40
                 and abs(bins[k] - bins[k - 1]) >= P["loud_jump_lu"] + 2]
        rep["audio"] = {"integrated_lufs": I, "true_peak_dbfs": peak, "momentary_per_half_s": bins, "jumps": jumps}
        if I is not None and not (P["lufs_lo"] <= I <= P["lufs_hi"]):
            flag("loudness", f"integrated {I} LUFS (aim {P['lufs_lo']} to {P['lufs_hi']})", sev="fix")
        if peak is not None and peak > -1.0:
            flag("loudness", f"true peak {peak} dBFS: may clip on upload", sev="fix")
        for j in jumps[:6]:
            flag("loudness", f"loudness jumps {j['from']} -> {j['to']} LUFS", j["t"])
        if spec["audio_channels"] == 2:
            r = run(["ffmpeg", "-v", "info", "-i", v, "-af", "astats=measure_overall=none:measure_perchannel=RMS_level",
                     "-f", "null", "-"]).stderr
            rms = [float(x) for x in re.findall(r"RMS level dB: (-?[\d.]+)", r)]
            if len(rms) >= 2 and abs(rms[0] - rms[1]) > 6:
                rep["audio"]["channel_imbalance_db"] = round(rms[0] - rms[1], 1)
                flag("loudness", f"left/right imbalance {rms[0] - rms[1]:+.1f} dB (voice on one ear)", sev="block")
        mu = ({"method": "gaps between words (--no-split)", "voice_minus_music_median": voice_gap_method(v, words)}
              if a.no_split else music_split(v, words, dur, work, P))
        rep["music"] = mu
        med = mu.get("voice_minus_music_median")
        if med is not None and med < P["music_under_voice_min"]:
            flag("music", f"music only {med} LU under the voice (median; aim ~{P['music_under_voice_target']})", sev="fix")
        if med is not None and med > P["music_under_voice_max"]:
            flag("music", f"music {med} LU under the voice: probably inaudible on a phone (aim ~{P['music_under_voice_target']})")
        if mu.get("music_present_share") is not None and mu["music_present_share"] < 0.3:
            flag("music", f"music audible in only {mu['music_present_share']:.0%} of the video: is there a bed?")
        if mu.get("music_opens_quiet"):
            flag("music", f"music starts {-mu['music_first_2s_vs_median_db']:.0f} dB quieter than the rest: start the track on a full/loud section", 0, "fix")
        if mu.get("too_loud_at"):
            flag("music", f"music too close to the voice at {mu['too_loud_at'][:8]} s", mu["too_loud_at"][0])

    # on-screen text + faces
    samples = vision(v, 1.0 if a.fast else 0.5)
    if samples is None:
        rep["vision"] = "unavailable (swiftc / Apple Vision): safe zones, title and typos must be checked by eye"
        issues, timeline, face_hits = [], [], []
    else:
        issues, timeline, face_hits = text_layout(samples, vw, vh, P)
        rep["faces_seen_share"] = round(sum(1 for s in samples if s.get("faces")) / max(1, len(samples)), 2)
    json.dump(timeline, open(out / "ocr.json", "w"), indent=0)
    rep["text_outside_safe_zone"] = issues[:80]
    for it in issues[:12]:
        flag("safe_zone", f"'{it['text'][:40]}' crosses the {', '.join(it['where'])}", it["t"], "fix")
    rep["text_over_face"] = face_hits[:40]
    for m in [m for m in face_hits if not (P.get("captions_may_sit_high") and m["covers"] == "eyes")][:6]:
        flag("face", f"'{m['text'][:40]}' sits over the {m['covers']}", m["t"], "fix")
    rep["title"] = tw = title_window(timeline, dur, words) if samples is not None else {"present": None}
    if tw.get("present") is False:
        flag("title", "no title found in the first 1.5 s (check by eye: it may come in late or be an image)", 0, "fix")
    elif tw.get("present"):
        if tw["stays_to_end"] and dur > P["title_max_s"] + 5:
            flag("title", "title stays on screen the whole video", tw["last_s"])
        elif tw["on_screen_s"] > P["title_max_s"] + 1:
            flag("title", f"title stays {tw['on_screen_s']} s (take it off after ~{P['title_min_s']:.0f}-{P['title_max_s']:.0f} s)", tw["last_s"])
        if P.get("title_min_width") and tw["width_pct"] < P["title_min_width"] * 100 - 5:
            flag("title", f"title only {tw['width_pct']:.0f}% of the frame wide (aim {P['title_min_width']:.0%}+)", tw["first_s"], "fix")
        if tw["on_screen_s"] < P["title_min_s"] - 1:
            flag("title", f"title only {tw['on_screen_s']} s: too short to read (aim {P['title_min_s']:.0f}+ s)", tw["first_s"], "fix")
    rep["numbers_on_screen_vs_said"] = nums = numbers_check(timeline, words)
    for n in nums[:6]:
        flag("numbers", f"screen says {n['on_screen']} but nearby speech says {n['said_nearby']}", n["t"])
    money_words = {"dollars", "dollar", "grand", "k", "revenue", "mrr", "month", "profit", "cash", "per", "a"}
    fmt = []
    for x in timeline:
        if re.search(r"\bpercent\b", x["text"], re.I):
            fmt.append({"t": x["t"], "text": x["text"], "fix": "use % not 'percent'"})
        for m in re.finditer(r"(?<![$\d])(\d{1,3}(?:,\d{3})+|\d{4,}|\d+(?:\.\d+)?\s?[kKmM])\b(?!\s?%)", x["text"]):
            ctx = {re.sub(r"[^a-z]", "", w["w"].lower()) for w in words if abs(w["s"] - x["t"]) <= 3}
            if ctx & money_words and not re.search(r"(19|20)\d\d", m.group(1)):
                fmt.append({"t": x["t"], "text": x["text"], "fix": f"'{m.group(1)}' is money: write it with $ (e.g. $100k/mo)"})
    seen_fmt = set()
    rep["money_format"] = [f for f in fmt if not (f["fix"] in seen_fmt or seen_fmt.add(f["fix"]))][:20]
    for f in rep["money_format"][:6]:
        flag("money_format", f"'{f['text'][:40]}': {f['fix']}", f["t"], "fix")
    rep["possible_typos"] = typos = typo_check(timeline, words)
    for ty in (typos or [])[:10]:
        flag("spelling", f"'{ty['word']}' in '{ty['text'][:40]}': typo?", ty["t"])
    inc = sorted({(x["t"], x["text"]) for x in timeline if INCOME.search(x["text"])})
    rep["income_figures_on_screen"] = [{"t": t, "text": s} for t, s in inc][:20]
    if inc:
        sev = "block" if P["income_figures"] == "block" else "check"
        flag("compliance", f"income figure on screen: '{inc[0][1][:50]}'"
             + (" (no income figures)" if sev == "block" else " (needs real proof and a disclaimer)"), inc[0][0], sev)

    # black / frozen
    bd = run(["ffmpeg", "-v", "info", "-i", v, "-vf", "blackdetect=d=0.15:pix_th=0.08,freezedetect=n=0.003:d=1.0",
              "-an", "-f", "null", "-"]).stderr
    rep["black"] = [(float(x), float(y)) for x, y in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", bd)]
    rep["frozen_from"] = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", bd)]
    for b0, b1 in rep["black"]:
        flag("black", f"black frames {b0:.2f}-{b1:.2f} s" + (" (black tail: cut it)" if b1 >= dur - 0.2 else ""), b0,
             "block" if b1 >= dur - 0.2 else "fix")
    for f0 in rep["frozen_from"][:4]:
        flag("frozen", "picture frozen 1 s+", f0)

    # frames to watch: 0.5 s apart for the first 10 s, 1 s after, just after every change, the end
    times = sorted({round(x * 0.5, 2) for x in range(20)} | {float(s) for s in range(10, int(dur))}
                   | {round(min(c[0] + 0.15, dur - 0.05), 2) for c in ch} | {round(max(0, dur - 0.3), 2)})
    frames = [(t, grab(v, t, out / "f" / f"{k:04d}.jpg", 720)) for k, t in enumerate(x for x in times if x < dur)]
    frames = [(t, p) for t, p in frames if p]
    tilts, warm, dark, blown = tilt_and_colour(frames)
    bad_tilt = [x for x in tilts if abs(x[1]) >= P["tilt_deg"]]
    rep["tilt"] = {"median_deg": round(float(np.median([x[1] for x in tilts])), 2) if tilts else None, "over_limit": bad_tilt[:40]}
    # mic arms, chair lines and hand gestures tilt single frames; a real crooked camera tilts most of them the same way
    same_way = max(sum(1 for x in tilts if x[1] >= P["tilt_deg"]), sum(1 for x in tilts if x[1] <= -P["tilt_deg"]))
    if tilts and same_way >= max(3, 0.5 * len(tilts)):
        flag("tilt", f"{len(bad_tilt)} frames tilted {P['tilt_deg']} deg+ (first at {bad_tilt[0][0]} s: {bad_tilt[0][1]} deg)", bad_tilt[0][0])
    rep["colour"] = {"warm_b_median": round(float(np.median([x[1] for x in warm])), 1) if warm else None,
                     "warm_frames": [x for x in warm if x[1] > P["warm_cast"]][:40],
                     "crushed_frames": [x for x in dark if x[1] > 0.35][:20],
                     "blown_frames": [x for x in blown if x[1] > 0.15][:20]}
    if rep["colour"]["warm_b_median"] and rep["colour"]["warm_b_median"] > P["warm_cast"]:
        flag("colour", f"warm/yellow cast across the video (b* {rep['colour']['warm_b_median']})")
    if len(rep["colour"]["blown_frames"]) > 3:
        flag("colour", f"{len(rep['colour']['blown_frames'])} frames with blown highlights (HDR not converted?)", rep["colour"]["blown_frames"][0][0])

    change_at = {round(min(c[0] + 0.15, dur - 0.05), 2): c[1] for c in ch}
    tiles = []
    for k, (t, p) in enumerate(frames):
        nxt = frames[k + 1][0] if k + 1 < len(frames) else dur
        tiles.append(tile(guides(Image.open(p).convert("RGB"), P), f"{t:.1f}s" + (f" {change_at[t]}" if t in change_at else ""),
                          said(t - 0.25, nxt)))
    (out / "sheets").mkdir(exist_ok=True)
    for old in (out / "sheets").glob("*.jpg"):
        old.unlink()
    rep["sheets"] = [grid(tiles[i:i + 24], 6, out / "sheets" / f"{i // 24:03d}.jpg") for i in range(0, len(tiles), 24)]

    crops = []
    for t in np.linspace(min(1.0, dur / 2), max(0, dur - 0.6), 4):
        full = Image.open(grab(v, t, out / "f" / "c.jpg")).convert("RGB")
        fw, fh = full.size
        c45, c34 = (fh - fw * 5 / 4) / 2, (fh - fw * 4 / 3) / 2
        views = [(guides(full.copy(), P), "full"), (full.crop((0, int(c45), fw, int(fh - c45))), "4:5 home feed"),
                 (full.crop((0, int(c34), fw, int(fh - c34))), "3:4 profile grid"),
                 (full.crop((int(fw * 0.09), 0, int(fw * 0.91), fh)), "Reels, -9% sides")]
        crops += [tile(fit(im), f"{t:.1f}s {lab}", "") for im, lab in views]
    rep["crops"] = grid(crops, 4, out / "crops.jpg")

    def strip(ts, name, ctx):
        got = [(t, grab(v, t, out / "f" / f"{name}{k}.jpg", 720)) for k, t in enumerate(ts) if 0 <= t < dur]
        return grid([tile(guides(Image.open(p).convert("RGB"), P), f"{t:.2f}s", ctx(t)) for t, p in got if p],
                    6, out / f"{name}.jpg")
    rep["start"] = strip((0, 0.07, 0.15, 0.3, 0.5, 1.0), "start", lambda t: said(0, t + 0.3))
    # the very last frame often can't be seeked to: step back until ffmpeg returns one
    rep["end"] = strip(list(np.linspace(max(0, dur - 1.5), dur - 0.12, 6)), "end", lambda t: said(t - 0.5, t + 0.1))

    merged = {}
    for f in flags:
        key = (f["kind"], re.sub(r"[\d.]+% in", "", f["msg"]))
        if key in merged:
            m = merged[key]
            if f["t"] is not None:
                m["until"] = max(m.get("until") or f["t"], f["t"])
        else:
            merged[key] = dict(f)
    flags = list(merged.values())
    for f in flags:   # text touching the frame edge is usually words inside the footage, cut by the crop
        if f["kind"] == "safe_zone" and re.search(r"\(0% in", f["msg"]):
            f["severity"], f["msg"] = "check", f["msg"] + " (touches the frame edge: footage text, or the editor's?)"
    rep["auto_flags"] = sorted(flags, key=lambda f: ({"block": 0, "fix": 1, "check": 2}[f["severity"]], f["t"] or 0))
    (out / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    shutil.rmtree(out / "f", ignore_errors=True)
    shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"out": str(out), "sheets": len(rep["sheets"]), "auto_flags": rep["auto_flags"]}, indent=1, default=str))


if __name__ == "__main__":
    from heavy import guard; guard()                  # one heavy job at a time
    main()
