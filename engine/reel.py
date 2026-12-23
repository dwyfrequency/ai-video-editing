#!/usr/bin/env python3
"""Vertical reels (1080x1920) from one talking clip and a plan. Three styles, one renderer:

  green   the speaker cut out over a 2x2 of pictures, Notes pages, white cards, live drawings and full pictures
  talk    a stage, workshop or podcast shot cropped to follow the speaker, with cards and second shots
  band    a wide clip or screen share kept whole on black, title above, captions below

  reel.py plan.json --stills            one still near the end of every scene, plus the first frame, on one sheet
  reel.py plan.json --stills 0 4.2 9    stills at these seconds
  reel.py plan.json                     the finished MP4 and a check sheet

The plan is described in skills/green-screen/SKILL.md and skills/talk-clip/SKILL.md. Paths in it are relative to the plan."""
import argparse, functools, json, math, subprocess, sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ENG = Path(__file__).resolve().parent
sys.path.insert(0, str(ENG))
import marker, media  # noqa: E402

W, H = 1080, 1920
POP = ENG.parent / "skills/explainer-short/assets/fonts"
SUP = Path("/System/Library/Fonts/Supplemental")
INK, GREY, RED, GREEN = (17, 17, 17), (125, 125, 132), (226, 32, 38), (38, 168, 84)
VIDEO = (".mp4", ".mov", ".webm", ".m4v")
WARN = []
MEASURE = ImageDraw.Draw(Image.new("RGB", (8, 8)))
STYLES = {"green": ("grid", "picture", "notes", "card", "speaker", "cta"), "talk": ("speaker", "card", "split", "cta"),
          "band": ("speaker", "cta")}
FACE_H, HAIR_Y = 200, 1290            # green: face height, and where the hair starts
CAP_Y = {"green": 1176, "speaker": 1330, "talk": 1010}


def warn(s):
    if s not in WARN: WARN.append(s)


# ---------------------------------------------------------------- type
@functools.lru_cache(None)
def font(kind, size):
    size = int(size)
    if kind in ("serif", "serifi"):
        p = SUP / ("Georgia Bold.ttf" if kind == "serif" else "Georgia Bold Italic.ttf")
        return ImageFont.truetype(str(p if p.exists() else POP / "Poppins-Bold.ttf"), size)
    if kind in ("ui", "uib"):         # the Mac's own system font, for the Notes page
        try:
            f = ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", size); f.set_variation_by_name("Bold" if kind == "uib" else "Regular"); return f
        except Exception: kind = "bold" if kind == "uib" else "medium"
    return ImageFont.truetype(str(POP / {"bold": "Poppins-Bold.ttf", "medium": "Poppins-Medium.ttf", "caps": "Poppins-ExtraBoldItalic.ttf"}[kind]), size)


def width(t, f): return MEASURE.textlength(t, font=f)


def fitted(kind, size, text, most, least=26):
    while size > least and width(text, font(kind, size)) > most: size -= 2
    if width(text, font(kind, size)) > most: warn(f'too long to fit, shorten it: "{text}"')
    return font(kind, size)


def text(t, f, col=INK, pad=8, stroke=0, strokefill=(0, 0, 0)):
    a, b, c, d = MEASURE.textbbox((0, 0), t, font=f, stroke_width=stroke)
    asc, desc = f.getmetrics()                                  # full line height, so words on one line share a baseline
    im = Image.new("RGBA", (int(c - min(a, 0)) + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - min(a, 0), pad), t, font=f, fill=col, stroke_width=stroke, stroke_fill=strokefill)
    return im


def box(w, h, r, fill, outline=None, line=0):
    im = Image.new("RGBA", (int(w) * 2, int(h) * 2), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, im.width - 1, im.height - 1), r * 2, fill=fill, outline=outline, width=line * 2)
    return im.resize((int(w), int(h)), Image.LANCZOS)


def shadow(im, blur=20, a=70, dy=12):
    """-> picture with a soft shadow, and how far its corner moved."""
    p = blur * 3; o = Image.new("RGBA", (im.width + 2 * p, im.height + 2 * p), (0, 0, 0, 0))
    s = Image.new("RGBA", im.size, (0, 0, 0, 0)); s.putalpha(im.getchannel("A").point(lambda v: v * a // 255))
    o.paste(s, (p, p + dy)); o = o.filter(ImageFilter.GaussianBlur(blur)); o.alpha_composite(im, (p, p)); return o, p


def over(fr, im, x, y, alpha=1.0):
    x, y = int(round(x)), int(round(y)); h, w = im.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(fr.shape[1], x + w), min(fr.shape[0], y + h)
    if x1 <= x0 or y1 <= y0 or alpha <= 0: return
    p = im[y0 - y:y1 - y, x0 - x:x1 - x]; a = p[..., 3:].astype(np.float32) * (alpha / 255); r = fr[y0:y1, x0:x1]
    r[:] = (r * (1 - a) + p[..., :3] * a + .5).astype(np.uint8)


class Layer:
    """One element: it eases in at `t` (or is there from the first frame), wipes from the left, or grows from its foot."""
    def __init__(self, im, x, y, t=None, until=1e9, how="rise"):
        self.im, self.x, self.y, self.t, self.until, self.how = np.asarray(im), x, y, t, until, how

    def draw(self, fr, t):
        if t >= self.until or (self.t is not None and t < self.t - 1e-6): return
        q = 1 if self.t is None else min(1, (t - self.t + .04) / (.3 if self.how != "rise" else .16)); q = 1 - (1 - q) ** 3
        h, w = self.im.shape[:2]
        if self.how == "wipe": over(fr, self.im[:, :max(2, int(w * q))], self.x, self.y)
        elif self.how == "grow": k = max(2, int(h * q)); over(fr, self.im[:k], self.x, self.y + h - k)
        else: over(fr, self.im, self.x, self.y + (1 - q) * 14, q)


# ---------------------------------------------------------------- pictures
class Pic:
    """A still or a silent video. In the plan: "file.jpg" or {"src", "x", "y" (0-1, what to keep in view), "crop": [l, t, r, b], "from": s}."""
    def __init__(self, v, base):
        v = {"src": v} if isinstance(v, str) else v
        p = Path(v["src"]).expanduser(); self.path = p if p.is_absolute() else base / p
        if not self.path.exists(): sys.exit(f"picture not found: {self.path}")
        self.fx, self.fy, self.crop, self.start = v.get("x", .5), v.get("y", .35), v.get("crop"), v.get("from", 0)
        self.video = self.path.suffix.lower() in VIDEO; self.at = -1; self.cap = None
        if self.video: self.cap = cv2.VideoCapture(str(self.path)); self.im = self.read(0)
        else:
            im = Image.open(self.path); bg = Image.new("RGBA", im.size, "white"); bg.alpha_composite(im.convert("RGBA")); self.im = self.cut(np.asarray(bg.convert("RGB")))

    def cut(self, im):
        if not self.crop: return im
        h, w = im.shape[:2]; l, t, r, b = self.crop; return im[int(t * h):int(b * h), int(l * w):int(r * w)]

    def read(self, t):
        want = t + self.start; fps = self.cap.get(cv2.CAP_PROP_FPS) or 30; n = int(want * fps)
        n = min(n, int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT)) - 2)       # past its end it holds the last frame
        if n == self.at: return self.im
        if not 0 <= n - self.at < 90: self.cap.set(cv2.CAP_PROP_POS_FRAMES, n); self.at = n - 1
        ok, f = False, None
        while self.at < n: ok, f = self.cap.read(); self.at += 1
        if ok: self.im = self.cut(cv2.cvtColor(f, cv2.COLOR_BGR2RGB))
        return self.im

    def cover(self, w, h):
        im = self.im; s = max(w / im.shape[1], h / im.shape[0])
        if s > 2.6: warn(f"{self.path.name}: blown up {s:.1f}x, it will look soft; use a bigger picture")
        b = cv2.resize(im, (math.ceil(im.shape[1] * s), math.ceil(im.shape[0] * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        x, y = int((b.shape[1] - w) * self.fx), int((b.shape[0] - h) * self.fy); return b[y:y + h, x:x + w]

    def inside(self, w, h):
        im = self.im; s = min(w / im.shape[1], h / im.shape[0])
        if s > 2.6: warn(f"{self.path.name}: blown up {s:.1f}x, it will look soft; use a bigger picture")
        return cv2.resize(im, (round(im.shape[1] * s), round(im.shape[0] * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)


def rgba(im, r=0):
    im = Image.fromarray(im).convert("RGBA")
    if r: im.putalpha(box(im.width, im.height, r, (255, 255, 255, 255)).getchannel("A"))
    return im


def tick(ok, s):
    im = Image.new("RGBA", (s * 2, s * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(im); d.ellipse((0, 0, 2 * s - 1, 2 * s - 1), fill=GREEN if ok else RED)
    k = lambda *q: [(a * 2 * s, b * 2 * s) for a, b in q]
    for ln in ([k((.27, .52), (.44, .69), (.74, .34))] if ok else [k((.32, .32), (.68, .68)), k((.68, .32), (.32, .68))]):
        d.line(ln, fill="white", width=int(s * .2), joint="curve")
    return im.resize((s, s), Image.LANCZOS)


# ---------------------------------------------------------------- the reel
class Reel:
    def __init__(self, path):
        self.dir = path.parent; self.P = P = json.loads(path.read_text()); self.name = path.stem
        self.style = P.get("style"); self.work = self.dir / "work"; self.work.mkdir(exist_ok=True)
        if self.style not in STYLES: sys.exit(f'"style" must be one of: {", ".join(STYLES)}')
        at = lambda v: (lambda p: p if p.is_absolute() else self.dir / p)(Path(v).expanduser())
        self.src, self.out = at(P["source"]), at(P.get("out", f"{path.stem}.mp4"))
        if self.out.resolve() == self.src.resolve(): sys.exit("out is the same file as source")
        if not P.get("words"): sys.exit('the plan needs "words": run engine/transcribe.py on the source first')
        self.words = json.loads(at(P["words"]).read_text())
        h = P.get("accent", "#1F5EFF").lstrip("#"); self.accent = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        self.prepare(); self.plan_scenes(); self.plan_captions(); self.plan_title()
        if self.style == "talk": self.tight()

    # ---- source: one plain copy at a steady frame rate, then the cut-out and the face
    def prepare(self):
        st = json.loads(media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer,r_frame_rate", "-of", "json", str(self.src)]).stdout)["streams"][0]
        if st.get("color_transfer") in ("arib-std-b67", "smpte2084"): sys.exit("HDR source: export it as SDR (Rec.709 H.264) first")
        a, b = map(int, st["r_frame_rate"].split("/")); self.fps = min(30, a / b)
        w, h, self.total = media.probe(self.src); k = min(1, 1920 / max(w, h)); self.sw, self.sh = int(w * k) // 2 * 2, int(h * k) // 2 * 2
        if self.style == "band" and w <= h: sys.exit("the band style needs a wide (landscape) clip")
        s = self.src.stat(); key = f"{self.src.stem}-{s.st_size}-{int(s.st_mtime)}"; self.base = self.work / f"{key}.base.mp4"
        if not self.base.exists():
            tmp = self.base.with_suffix(".part.mp4")
            media.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(self.src), "-vf", f"fps={self.fps},scale={self.sw}:{self.sh}:flags=lanczos,format=yuv420p", "-an",
                       "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-g", "15", str(tmp)]); tmp.replace(self.base)
        self.N = int(media.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(self.base)]).stdout.strip().strip(","))
        if self.style != "band": self.track(key)
        if self.style == "green":
            k = min(1, 720 / min(self.sw, self.sh)); self.mw, self.mh = int(self.sw * k) // 2 * 2, int(self.sh * k) // 2 * 2; self.mat = self.work / f"{key}.matte.mkv"
            if not self.mat.exists():
                tool = ENG / "matte"
                if not tool.exists(): sys.exit("the cut-out tool isn't built: run install.sh again (it needs Apple's command line tools)")
                tmp = self.mat.with_suffix(".part.mkv")
                p = subprocess.Popen([str(tool), str(self.base), str(self.mw), str(self.mh)], stdout=subprocess.PIPE)
                e = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{self.mw}x{self.mh}", "-r", str(self.fps), "-i", "pipe:0", "-c:v", "ffv1", str(tmp)], stdin=p.stdout)
                if p.wait() or e.returncode: sys.exit("the cut-out failed")
                tmp.replace(self.mat)

    def track(self, key):
        f = self.work / f"{key}.faces.jsonl"; every = .2
        if not f.exists():
            tool = ENG / "vision_scan"
            if not tool.exists(): sys.exit("the face finder isn't built: run install.sh again (it needs Apple's command line tools)")
            f.write_text(media.run([str(tool), str(self.base), str(every), "1000000"]).stdout)
        rows = [json.loads(x) for x in f.read_text().splitlines()]; pts, last = [], None; hint = self.P.get("speaker_x")
        for r in rows:
            fs = [(x + w / 2, y + h / 2, h) for x, y, w, h in r["faces"]]
            if not fs: continue
            big = max(q[2] for q in fs)
            if last is None: c = min(fs, key=lambda q: abs(q[0] - hint * self.sw)) if hint is not None else max(fs, key=lambda q: q[2])
            else:
                c = min(fs, key=lambda q: abs(q[0] - last[0]) + abs(q[1] - last[1]))
                if abs(c[0] - last[0]) > 2.5 * last[2] and hint is None: c = max(fs, key=lambda q: q[2])     # the camera cut
                elif abs(c[0] - last[0]) > 2.5 * last[2] and c[2] < .7 * big: continue
            pts.append((r["t"], *c)); last = c
        if not pts: sys.exit("no face found: this needs one person with their face visible")
        p = np.array(pts); n = np.arange(self.N) / self.fps; self.fh = float(np.median(p[:, 3]))
        cuts = [0] + [i for i in range(1, len(p)) if np.hypot(*(p[i, 1:3] - p[i - 1, 1:3])) > 1.6 * self.fh] + [len(p)]
        self.face = np.zeros((self.N, 3), np.float32)
        for a, b in zip(cuts, cuts[1:]):                         # smooth inside each camera shot, jump between them
            g = p[a:b]; on = (n >= (g[0, 0] - every / 2 if a else 0)); v = np.stack([np.interp(n, g[:, 0], g[:, j]) for j in (1, 2, 3)], 1)
            s = int(self.fps * .9) * 2 + 1; pad = np.pad(v, ((s, s), (0, 0)), "edge"); v = cv2.GaussianBlur(pad, (1, s), s / 5)[s:-s]; self.face[on] = v[on]

    # ---- the plan
    def cue(self, v, after=0.0):
        if v is None or isinstance(v, (int, float)): return v
        ws = [w for w in self.words if w["s"] >= after - .05]; toks = [media.norm(w["w"]) for w in ws]
        for alt in v.split("|"):
            want = [media.norm(x) for x in alt.split() if media.norm(x)]
            for i in range(len(toks) - len(want) + 1):
                if want and toks[i:i + len(want)] == want: return ws[i]["s"]
        sys.exit(f'"{v}" is not said after {after:.1f}s')

    def plan_scenes(self):
        S = self.P.get("scenes") or [{"at": 0, "type": "speaker"}]; t = 0.0
        for i, s in enumerate(S):
            if s.get("type") not in STYLES[self.style]: sys.exit(f'scene {i + 1}: a {self.style} reel can use: {", ".join(STYLES[self.style])}')
            s["a"] = 0.0 if i == 0 else self.cue(s["at"], t)
            if i and s["a"] <= t: sys.exit(f"scene {i + 1} starts at {s['a']:.1f}s, not after the one before it")
            t = s["a"]
        for s, z in zip(S, S[1:] + [None]):
            s["b"] = z["a"] if z else self.N / self.fps; d = s["b"] - s["a"]
            if s["type"] in ("picture", "notes", "grid") and d > 6: warn(f"{s['a']:.1f}s: this {s['type']} stays {d:.1f}s; split it or change something on it")
            if d < .8: warn(f"{s['a']:.1f}s: only {d:.1f}s on screen, too short to read")
            s["pics"] = [Pic(p, self.dir) for p in (s["pics"] if "pics" in s else [s["pic"]] if "pic" in s else [])]; s["L"] = []; s["bg"] = None
            getattr(self, "make_" + s["type"], lambda s: None)(s)
        self.S = S

    def plan_title(self):
        self.title, T = [], self.P.get("title")
        if not T: return
        T = [T] if isinstance(T, str) else T; end = self.cue(self.P.get("title_until")) or (self.S[0]["b"] if len(self.S) > 1 else 4.0)
        if self.style == "band":
            z = next((s["a"] for s in self.S if s["type"] == "cta"), 1e9); self.title = [self.band_title(T, None, z)]
        elif self.style == "green":
            ims = []
            for l in T:
                small = l.startswith("("); f = fitted("bold", 45 if small else 62, l, 860); w = int(width(l, f)) + 58; h = 72 if small else 94
                im = box(w, h, 20, (255, 255, 255, 255)); ImageDraw.Draw(im).text((w / 2, h / 2 + 2), l, font=f, fill=INK, anchor="mm"); ims.append(im)
            self.title = [self.stack(ims, 902, end)]
        else:                                                    # talk: under the chin for the whole time it is up
            n = np.arange(0, max(1, min(self.N, int(end * self.fps))), 5); half = 46 * len(T)
            chin = max((self.place(i, H, .34)[1, 1] * (self.face[i, 1] + .62 * self.fh) + self.place(i, H, .34)[1, 2]) for i in n)
            cy = min(1300, max(880, chin + half + 20)); self.title = [self.stack(self.boxes(T), int(cy), end)]; self.under = int(cy) + half + 60
        if end < 2.5 and self.style != "band": warn(f"the title is only up for {end:.1f}s")

    def tight(self):
        """talk: warn when captions would sit on the mouth."""
        n = [i for s in self.S if s["type"] != "split" for i in range(int(s["a"] * self.fps), min(self.N, int(s["b"] * self.fps)), 10)]
        bad = [i / self.fps for i in n if self.place(i, H, .34)[1, 1] * (self.face[i, 1] + .35 * self.fh) + self.place(i, H, .34)[1, 2] > CAP_Y["talk"] - 40]
        if len(bad) > .1 * len(n): warn(f"the face is too close for this layout (first at {bad[0]:.1f}s): captions land on the mouth. Use split scenes or the band style")

    def boxes(self, lines):
        ims = []
        for l in lines:
            f = fitted("caps", 60, l.upper(), 860); w = int(width(l.upper(), f)) + 54; im = box(w, 86, 10, self.accent + (255,))
            ImageDraw.Draw(im).text((w / 2, 44), l.upper(), font=f, fill="white", anchor="mm"); ims.append(im)
        return ims

    def stack(self, ims, cy, until, t=None):
        gap = 5; h = sum(i.height for i in ims) + gap * (len(ims) - 1); o = Image.new("RGBA", (W, h), (0, 0, 0, 0)); y = 0
        for i in ims: o.alpha_composite(i, ((W - i.width) // 2, y)); y += i.height + gap
        im, p = shadow(o, 12, 95, 6); return Layer(im, -p, cy - h // 2 - p, t, until)

    def band_title(self, lines, t, until):
        """White headline, the (line in brackets) smaller in the accent colour, sitting just above the picture."""
        rows = [text(l, fitted("bold", 40 if l.startswith("(") else 56, l, 980), self.accent if l.startswith("(") else (255, 255, 255)) for l in lines]
        h = sum(int(r.height * .82) for r in rows); o = Image.new("RGBA", (W, h + 30), (0, 0, 0, 0)); y = 0
        for r in rows: o.alpha_composite(r, ((W - r.width) // 2, y)); y += int(r.height * .82)
        return Layer(o, 0, self.band_y() - h - 22, t, until)

    def band_y(self):
        c = self.P.get("crop", [0, 0, 1, 1]); self.bh = round(W * self.sh * (c[3] - c[1]) / (self.sw * (c[2] - c[0]))); return (H - self.bh) // 2 - 40

    def plan_captions(self):
        """green: one word at a time. talk and band: short phrases, broken at pauses and punctuation."""
        fix = self.P.get("fixes", {}); bold = {media.norm(x) for x in self.P.get("bold", [])}; self.caps = []
        ws = [dict(w, w=fix.get(w["w"].strip(".,?!"), w["w"].strip(".,") if self.style == "green" else w["w"])) for w in self.words]
        if not self.P.get("captions", True): return
        most = 1 if self.style == "green" else 4; cur = []
        for i, w in enumerate(ws):
            cur.append(w); nxt = ws[i + 1] if i + 1 < len(ws) else None
            if len(cur) >= most or not nxt or nxt["s"] - w["e"] > .35 or w["w"][-1:] in ".?!,": self.caps.append(cur); cur = []
        out = []
        for i, c in enumerate(self.caps):
            z = self.caps[i + 1][0]["s"] if i + 1 < len(self.caps) else self.N / self.fps; z = min(z, c[-1]["e"] + .5)
            if self.style == "green":
                f = fitted("bold", 58, c[0]["w"], 900); im = text(c[0]["w"], f, (255, 255, 255), 14, 7)
            else:
                size = 54 if self.style == "talk" else 50; parts = []
                while True:
                    parts = [text(w["w"] + " ", font("bold" if self.style == "band" or media.norm(w["w"]) in bold else "medium", size), (255, 255, 255), 0) for w in c]
                    if sum(p.width for p in parts) < 960 or size < 36: break
                    size -= 2
                im = Image.new("RGBA", (sum(p.width for p in parts) + 24, max(p.height for p in parts) + 24), (0, 0, 0, 0)); x = 12
                for p in parts: im.alpha_composite(p, (x, 12 + im.height - 24 - p.height)); x += p.width
                if self.style == "talk" or self.P.get("captions") == "over":
                    s = Image.new("RGBA", im.size, (0, 0, 0, 0)); s.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda v: min(255, int(v * 1.3)))); s.alpha_composite(im); im = s
            out.append((c[0]["s"], z, np.asarray(im)))
        self.caps = out

    # ---- scenes
    def make_grid(self, s):
        if len(s["pics"]) != 4: sys.exit(f"{s['a']:.1f}s: a grid needs exactly 4 pics")
        g = np.zeros((H, W, 3), np.uint8); hw, hh = W // 2 - 3, H // 2 - 3
        for i, p in enumerate(s["pics"]): x, y = (i % 2) * (W // 2 + 3), (i // 2) * (H // 2 + 3); g[y:y + hh, x:x + hw] = p.cover(hw, hh)
        s["bg"] = g

    def make_picture(self, s):
        if len(s["pics"]) != 1: sys.exit(f"{s['a']:.1f}s: a picture scene needs one pic")
        if not s["pics"][0].video: s["bg"] = self.picture(s)

    def picture(self, s):
        p = s["pics"][0]
        if not s.get("whole"): return p.cover(W, H)
        small = cv2.GaussianBlur(cv2.resize(p.im, (108, 192)), (0, 0), 9); g = (cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC) * .6).astype(np.uint8)
        im = p.inside(W, 860); y = 300 + (860 - im.shape[0]) // 2; x = (W - im.shape[1]) // 2; g[y:y + im.shape[0], x:x + im.shape[1]] = im; return g

    def make_notes(self, s):
        """A page in the phone's Notes app: headline typed word by word, then a picture or a live drawing."""
        pg = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(pg); yel = (226, 164, 0); tm = self.P.get("clock", "9:41")
        d.text((96, 44), tm, font=font("uib", 44), fill="black")
        for k in range(4): d.rounded_rectangle((842 + k * 16, 70 - k * 7, 853 + k * 16, 78), 3, fill="black")
        d.rounded_rectangle((924, 52, 990, 82), 9, outline=(160, 160, 160), width=3); d.rounded_rectangle((929, 57, 972, 77), 5, fill="black")
        d.line([(58, 148), (40, 168), (58, 188)], fill=yel, width=7, joint="curve"); d.text((74, 140), "Notes", font=font("ui", 50), fill=yel)
        d.rounded_rectangle((850, 150, 888, 192), 5, outline=yel, width=5); d.rectangle((858, 146, 880, 158), fill="white")
        d.line([(869, 128), (869, 172)], fill=yel, width=5); d.line([(856, 140), (869, 127), (882, 140)], fill=yel, width=5); d.ellipse((930, 140, 990, 200), outline=yel, width=5)
        for k in range(3): d.ellipse((941 + k * 13, 166, 949 + k * 13, 174), fill=yel)
        s["bg"] = np.asarray(pg).copy(); y, n = 290, 0
        for i, line in enumerate(s.get("head", [])):
            f = fitted("serifi" if i else "serif", 92, line, 940); x = 64
            for w in line.split(): s["L"].append(Layer(text(w, f, INK, 10), x - 10 + min(0, MEASURE.textbbox((0, 0), w, font=f)[0]), y - 10, s["a"] + n * .09 if n else None)); x += width(w + " ", f); n += 1
            y += f.size + 26
            if i: s["L"].append(Layer(box(x - 64 - width(" ", f), 7, 3, self.accent + (255,)), 64, y - 8, s["a"] + n * .09, how="wipe"))
        y += 30
        if s["pics"]:
            p = s["pics"][0]; im = p.inside(952, 1110 - y); a, q = shadow(rgba(im, 28), 14, 60, 8); s["L"].append(Layer(a, (W - im.shape[1]) // 2 - q, y - q, s["a"] + .2))
        self.drawing(s)

    def drawing(self, s):
        """Handwriting and drawings from marker.py. Positions are 0-1 of the whole frame."""
        if not s.get("draw"): return
        its = [dict(i, color=i.get("color", "black"), **({"at": self.cue(i["at"], s["a"])} if "at" in i else {})) for i in s["draw"]]
        b, w = marker.build({"boards": [{"at": s["a"], "until": s["b"] + 1, "items": its}]}, self.words, W, H, s["b"] + 9)
        for x in w: warn(f"{s['a']:.1f}s drawing: {x}")
        end = max((sp[1] for i in b[0]["items"] for sp in i["spans"]), default=0)
        if end > s["b"] - .2: warn(f"{s['a']:.1f}s: the drawing finishes at {end:.1f}s but the scene ends at {s['b']:.1f}s")
        s["ink"] = (marker.Canvas(W, H), b[0])

    def make_card(self, s, y=None):
        g = np.linspace(0, 1, H)[:, None, None]
        if self.style == "green": s["bg"] = np.broadcast_to(np.float32([244, 244, 246]) * (1 - g) + np.float32([216, 217, 221]) * g, (H, W, 3)).astype(np.uint8).copy()
        top = y if y is not None else 250 if self.style == "green" else 1130; s["L"] += self.card(s, top, 860 if self.style == "green" else 560)

    def card(self, s, top, most):
        """A white app window whose parts arrive on the words. kind: list, compare, number, bars, chat, doc."""
        kind, X, w = s.get("kind", "list"), 70, 940; parts = []; put = lambda im, x, y, t=None, how="rise": parts.append((im, x, y, t, how))
        when = lambda it, i: self.cue(it["at"], s["a"]) if isinstance(it, dict) and "at" in it else (s["a"] + .15 * i if i else None)
        name = lambda it: it if isinstance(it, str) else it["text"]; y = 84; its = s.get("items", [])
        if s.get("head"): put(text(s["head"], fitted("bold", 52, s["head"], w - 100)), 42, y); y += 96
        if kind == "list":
            step = min(104, (most - y - 20) // max(1, len(its)))
            for i, it in enumerate(its):
                v = it.get("mark") if isinstance(it, dict) else None; t = when(it, i)
                put(box(50, 50, 13, (255, 255, 255, 255), (200, 200, 206), 4), 50, y + 14); put(tick(v != "no", 54), 48, y + 12, t); put(text(name(it), fitted("medium", 46, name(it), w - 180)), 122, y); y += step
        elif kind == "compare":
            cw = (w - 132) // 2; hh = 0; size = min(fitted("bold", 42, it["text"], cw - 116).size for it in its[:2])
            for i, it in enumerate(its[:2]):
                x = 44 + i * (cw + 44); lines = it.get("lines", []); h = 110 + 66 * len(lines); t = when(it, i); hh = max(hh, h)
                put(box(cw, h, 24, (246, 246, 248, 255)), x, y, t); put(tick(it.get("mark") != "no", 54), x + 22, y + 24, t); put(text(it["text"], font("bold", size)), x + 84, y + 14, t)
                for k, l in enumerate(lines): put(text(l, fitted("medium", 36, l, cw - 50), GREY), x + 18, y + 96 + 66 * k, (t or s["a"]) + .15 * (k + 1))
            y += hh + 20
        elif kind == "number":
            f = fitted("bold", 230, s["big"], w - 120); im = text(s["big"], f, self.accent); put(im, (w - im.width) // 2, y - 30, self.cue(s.get("big_at"), s["a"])); y += int(f.size * 1.2)
            if s.get("sub"): im = text(s["sub"], fitted("medium", 44, s["sub"], w - 100), GREY); put(im, (w - im.width) // 2, y); y += 80
        elif kind == "bars":
            n = len(its); top_v = max(float(i["value"]) for i in its); bw = min(230, (w - 120) // n - 40); hh = min(420, most - y - 150); x0 = (w - n * bw - (n - 1) * 40) // 2
            for i, it in enumerate(its):
                h = max(12, int(hh * float(it["value"]) / top_v)); x = x0 + i * (bw + 40); t = when(it, i) or s["a"]; last = it.get("accent", i == n - 1)
                put(box(bw, h, 14, (self.accent if last else (205, 206, 212)) + (255,)), x, y + 60 + hh - h, t, "grow")
                lab = it.get("label", str(it["value"])); im = text(lab, fitted("bold", 44, lab, bw + 30)); put(im, x + (bw - im.width) // 2, y + hh - h - 14, t + .15)
                im = text(it["text"], fitted("medium", 34, it["text"], bw + 36), GREY); put(im, x + (bw - im.width) // 2, y + hh + 64)
            y += hh + 140
        elif kind == "chat":
            for i, it in enumerate(its):
                me = isinstance(it, dict) and it.get("me"); f = fitted("medium", 42, name(it), w - 240); bw = int(width(name(it), f)) + 60
                b = box(bw, 82, 34, (self.accent if me else (233, 233, 236)) + (255,)); ImageDraw.Draw(b).text((30, 41), name(it), font=f, fill="white" if me else INK, anchor="lm"); put(b, w - 44 - bw if me else 44, y + 6, when(it, i)); y += 100
        elif kind == "doc":
            for i, it in enumerate(its):
                t = when(it, i); f = fitted("medium", 44, name(it), w - 110)
                if isinstance(it, dict) and it.get("mark"): put(box(width(name(it), f) + 20, 58, 8, tuple(int(255 - (255 - c) * .22) for c in self.accent) + (255,)), 42, y + 10, (t or s["a"]) + .25, "wipe")
                put(text(name(it), f), 44, y, t); y += 80
        else: sys.exit(f'{s["a"]:.1f}s: card kind "{kind}" is not one of list, compare, number, bars, chat, doc')
        h = y + 26
        if h > most + 30: warn(f"{s['a']:.1f}s: the card is {h}px high, more than fits; use fewer lines")
        win = box(w, h, 28, (255, 255, 255, 255)); d = ImageDraw.Draw(win)
        for i, c in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))): d.ellipse((30 + 30 * i, 26, 48 + 30 * i, 44), fill=c)
        if s.get("title"): d.text((w / 2, 35), s["title"], font=fitted("medium", 28, s["title"], 640), fill=GREY, anchor="mm")
        d.line((0, 68, w, 68), fill=(238, 238, 241), width=2); top += max(0, (most - h) // 2) if self.style == "green" else 0; im, p = shadow(win, 24, 60, 14)
        return [Layer(im, X - p, top - p)] + [Layer(i, X + x, top + yy, t, how=how) for i, x, yy, t, how in parts]

    def make_split(self, s):
        """Top half: a picture, a second shot, or a card on a pale board. Bottom half: the speaker."""
        if not s["pics"]: s["top"] = np.full((H // 2, W, 3), 242, np.uint8); s["L"] += self.card(s, 210, 640)

    def make_cta(self, s):
        k = s["keyword"].upper(); n, t0 = 0, s["a"]
        if self.style == "band": s["L"].append(self.band_title([f'Comment "{k}"'] + ([f"({s['for']})"] if s.get("for") else []), t0, 1e9)); return
        if self.style == "talk": s["L"].append(self.stack(self.boxes([f'Comment "{k}"'] + ([s["for"]] if s.get("for") else [])), 1240, 1e9, t0)); return
        s["bg"] = np.full((H, W, 3), (248, 247, 240), np.uint8); y = 270
        for i, l in enumerate(s.get("head", [])):
            f = fitted("serifi" if i else "serif", 74, l, 920); im = text(l, f); x = (W - im.width) // 2; s["L"].append(Layer(im, x, y, t0 + .12 * i if i else None)); y += 96
            if i: s["L"].append(Layer(box(im.width - 16, 7, 3, self.accent + (255,)), x + 8, y - 2, t0 + .3, how="wipe"))
        y += 40
        if s["pics"]: im = rgba(s["pics"][0].inside(620, 330), 24)
        elif s.get("cover"):
            im = box(620, 300, 28, (20, 18, 30, 255)); d = ImageDraw.Draw(im); yy = 150 - 40 * (len(s["cover"]) - 1)
            for i, l in enumerate(s["cover"]): d.text((44, yy), l, font=fitted("bold", 62, l, 530), fill="white" if i == 0 else tuple(int(c + (255 - c) * .45) for c in self.accent), anchor="lm"); yy += 80
        else: im = None
        if im: a, p = shadow(im, 20, 90, 14); s["L"].append(Layer(a, (W - im.width) // 2 - p, y - p, t0 + .2)); y += im.height + 34
        im = text("Comment", font("medium", 46)); s["L"].append(Layer(im, (W - im.width) // 2, y, t0 + .3)); im = text(f"\u201c{k}\u201d", fitted("serifi", 104, k, 860)); s["L"].append(Layer(im, (W - im.width) // 2, y + 62, t0 + .3))
        if y + 200 > 1190: warn("the ending is too tall: shorten the headline or the cover")

    # ---- the speaker
    def cutout(self, src, m, n):
        """-> RGBA of the speaker placed on the frame, edges cleaned."""
        if not hasattr(self, "geo"):
            fx, fy, _ = np.median(self.face, 0); s = FACE_H / self.fh; hair = fy - .95 * self.fh; s = max(s, (H - HAIR_Y) / (self.sh - hair)); s *= self.P.get("speaker_size", 1)
            self.geo = np.float32([[s, 0, W * self.P.get("speaker_at", .5) - fx * s], [0, s, HAIR_Y - hair * s]])
            if self.geo[1, 2] + self.sh * s < H: self.geo[1, 2] = H - self.sh * s
            e = np.linspace(0, 1, self.mw); self.edge = np.clip(np.minimum(e, 1 - e) / .035, 0, 1).astype(np.float32)[None]
        a = m.astype(np.float32) / 255; g = cv2.cvtColor(cv2.resize(src, (self.mw, self.mh), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        bf = lambda v: cv2.boxFilter(v, -1, (9, 9)); mi, ma = bf(g), bf(a); k = (bf(g * a) - mi * ma) / (bf(g * g) - mi * mi + 1e-3); a = np.clip(bf(k) * g + bf(ma - k * mi), 0, 1)
        a = np.clip((a - .22) / .6, 0, 1); cnt, lab, st, _ = cv2.connectedComponentsWithStats((a > .3).astype(np.uint8))
        if cnt > 2:                                              # keep the body and anything big; drop loose scraps
            keep = np.isin(lab, [i for i in range(1, cnt) if st[i, 4] > .04 * st[1:, 4].max()]).astype(np.uint8); a *= cv2.dilate(keep, np.ones((5, 5), np.uint8))
        a = a * self.edge; M = self.geo.copy(); Ma = M.copy(); Ma[:, :2] *= self.sw / self.mw
        return cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LANCZOS4 if M[0, 0] > 1 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE), cv2.warpAffine(a, Ma, (W, H), flags=cv2.INTER_LINEAR)

    def place(self, n, h, face_y):
        """Where the source goes to fill a W x h window with the face centred and at `face_y`."""
        fx, fy, _ = self.face[min(n, self.N - 1)]; s = max(W / self.sw, h / self.sh); s = max(s, min(s * 1.25, .13 * h / self.fh)) * (self.P.get("zoom", 1))
        w0, h0 = W / s, h / s; x = np.clip(fx - w0 / 2, 0, self.sw - w0); y = np.clip(fy - face_y * h0, 0, self.sh - h0)
        return np.float32([[s, 0, -x * s], [0, s, -y * s]])

    def crop(self, src, n, h, face_y):
        return cv2.warpAffine(src, self.place(n, h, face_y), (W, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    # ---- one frame
    def frame(self, n, src, m):
        t = n / self.fps + 1e-6; s = [x for x in self.S if x["a"] <= t][-1]; k = s["type"]; cy = CAP_Y.get(self.style, 0)
        if self.style == "band":
            fr = np.zeros((H, W, 3), np.uint8); c = self.P.get("crop", [0, 0, 1, 1]); y = self.band_y()
            p = src[int(c[1] * self.sh):int(c[3] * self.sh), int(c[0] * self.sw):int(c[2] * self.sw)]; fr[y:y + self.bh] = cv2.resize(p, (W, self.bh), interpolation=cv2.INTER_AREA); cy = y + (round(self.bh * .6) if self.P.get("captions") == "over" else self.bh + 52)
        elif self.style == "talk":
            if k == "split":
                fr = np.zeros((H, W, 3), np.uint8); hh = H // 2
                if s["pics"]:
                    p = s["pics"][0]
                    if p.video: p.read(t - s["a"])
                    fr[:hh] = p.cover(W, hh)
                else: fr[:hh] = s["top"]
                fr[hh:] = self.crop(src, n, hh, .42); cy = hh
            else: fr = self.crop(src, n, H, .34)
            if not hasattr(self, "shade"):                       # a soft dark band keeps white captions readable on any shot
                y = np.arange(H, dtype=np.float32)[:, None, None]; self.shade = 1 - .45 * np.exp(-((y - 1010) / 130) ** 2); self.low = 1 - .72 * np.clip((y - 980) / 260, 0, 1); self.seam = 1 - .6 * np.exp(-((y - 960) / 70) ** 2)
            fr = (fr * (self.seam if k == "split" else self.low if k == "card" else self.shade)).astype(np.uint8)
        elif k == "speaker": fr = self.crop(src, n, H, .40); cy = CAP_Y["speaker"]
        else:
            if s["bg"] is not None: fr = s["bg"].copy()
            else: s["pics"][0].read(t - s["a"]); fr = self.picture(s)
        for l in s["L"]: l.draw(fr, t)
        if "ink" in s: o = s["ink"][0].frame(s["ink"][1], t); over(fr, o[..., [2, 1, 0, 3]], 0, 0)
        if self.style == "green" and k != "speaker" and s.get("speaker", True):
            if k == "grid":
                for l in self.title: l.draw(fr, t)
            pic, a = self.cutout(src, m, n); a = a[1000:, :, None]; fr[1000:] = (fr[1000:] * (1 - a) + pic[1000:] * a + .5).astype(np.uint8)
            if k != "grid":
                for l in self.title: l.draw(fr, t)
        else:
            for l in self.title: l.draw(fr, t)
        hide = self.style == "talk" and k == "cta"
        for a, z, im in self.caps:
            if a <= t < z and not hide:
                if self.style == "talk" and self.title and t < self.title[0].until: cy = max(cy, self.under)
                over(fr, im, (W - im.shape[1]) / 2, cy - im.shape[0] / 2)
        return fr

    # ---- reading and writing
    def grab(self, n):
        def one(path, w, h, pix, ch):
            for back in (0, 1, 3, 8):
                raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{max(0, (n - back - .4) / self.fps):.4f}", "-i", str(path), "-frames:v", "1", "-pix_fmt", pix, "-f", "rawvideo", "-"], capture_output=True).stdout
                if raw: return np.frombuffer(raw, np.uint8).reshape((h, w, 3) if ch == 3 else (h, w))
            sys.exit(f"no frame at {n / self.fps:.2f}s")
        return one(self.base, self.sw, self.sh, "rgb24", 3), one(self.mat, self.mw, self.mh, "gray", 1) if self.style == "green" else None

    def sheet(self, pics, path, cols=6):
        w, h = 300, 533; rows = math.ceil(len(pics) / cols); o = np.full((rows * (h + 34), cols * w, 3), 30, np.uint8)
        for i, (t, im) in enumerate(pics):
            x, y = i % cols * w, i // cols * (h + 34); o[y + 34:y + 34 + h, x:x + w] = cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA); cv2.putText(o, f"{t:.1f}s", (x + 8, y + 25), 0, .75, (255, 255, 255), 2)
        Image.fromarray(o).save(path, quality=90); print(path)

    def stills(self, ts):
        ts = ts or [0] + [max(s["a"], s["b"] - .15) for s in self.S]; pics = []
        for t in ts:
            n = min(self.N - 1, int(t * self.fps)); im = self.frame(n, *self.grab(n)); Image.fromarray(im).save(self.work / f"{self.name}-{t:.1f}.jpg", quality=92); pics.append((t, im))
        self.sheet(pics, self.work / f"{self.name}-stills.jpg")

    def render(self):
        rd = lambda p, pix: subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", "-i", str(p), "-pix_fmt", pix, "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=1 << 24)
        a, b = rd(self.base, "rgb24"), rd(self.mat, "gray") if self.style == "green" else None; self.out.parent.mkdir(parents=True, exist_ok=True); tmp = self.out.with_name(self.out.stem + ".part.mp4")
        e = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(self.fps), "-i", "-", "-i", str(self.src), "-map", "0:v", "-map", "1:a?",
                              "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                              "-c:a", "aac", "-b:a", "256k", "-t", f"{self.N / self.fps:.3f}", "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
        keep, pics = {int(i * self.fps) for i in range(int(self.N / self.fps) + 1)}, []
        for n in range(self.N):
            r = a.stdout.read(self.sw * self.sh * 3)
            if len(r) < self.sw * self.sh * 3: break
            m = None
            if b: q = b.stdout.read(self.mw * self.mh); m = np.frombuffer(q, np.uint8).reshape(self.mh, self.mw) if len(q) == self.mw * self.mh else m0; m0 = m
            im = self.frame(n, np.frombuffer(r, np.uint8).reshape(self.sh, self.sw, 3), m); e.stdin.write(im.tobytes())
            if n in keep: pics.append((n / self.fps, cv2.resize(im, (300, 533), interpolation=cv2.INTER_AREA)))
        e.stdin.close()
        if e.wait(): sys.exit("ffmpeg failed")
        tmp.replace(self.out); self.sheet(pics, self.work / f"{self.name}-check.jpg", 10); print(self.out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan"); ap.add_argument("--stills", nargs="*", type=float, metavar="T"); a = ap.parse_args()
    r = Reel(Path(a.plan).expanduser().resolve())
    r.stills(a.stills) if a.stills is not None else r.render()
    for w in WARN: print("  warning:", w)


if __name__ == "__main__":
    from heavy import guard; guard()                  # one heavy job at a time
    main()
