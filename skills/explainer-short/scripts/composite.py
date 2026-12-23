"""Explainer layout, 9:16. This file is the dark look; light.py draws the light one. Dark: board (dot-grid canvas, rounded speaker window,
head matted out above it) or full-frame close-up with eased zooms, then the overlay frames (graphics + captions) on top.
  composite.py <proj> test <frame> [<frame>...]   -> <proj>/work/test/c<frame>.jpg
  composite.py <proj> render <out.mov>            -> ProRes 422 HQ with the source audio
Numbers come from the skill's config.json; the clip's segments, zooms and source from <proj>/plan.py.
"""
import sys, os, json, subprocess, numpy as np, cv2, mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
from common import load_plan, preset, probe, MODELS, FF
PROJ = os.path.abspath(sys.argv[1])
PL = load_plan(PROJ); PR = preset(PL)
SEGS, FPS, N, seg_at, ZOOMS = PL.SEGS, PL.FPS, PL.N, PL.seg_at, PL.ZOOMS
HERE = os.path.join(PROJ, "work")
SRC = PL.SRC
SW, SH = probe(SRC)[:2]; OW, OH = 1080, 1920
WX0, WX1, WY, WR = PR["window"]["x0"], PR["window"]["x1"], PR["window"]["top"], PR["window"]["radius"]
FACE_H_ALL = None   # set after the face track loads

# ---------- face position per segment (median of the landmark track)
fj = json.load(open(os.path.join(HERE, "face.json")))
pts = np.array([p for p in fj["pts"] if p[1] is not None], float)
def seg_face(a, b):
    m = (pts[:, 0] >= a * FPS) & (pts[:, 0] < b * FPS)
    return np.median(pts[m, 1:3], axis=0) if m.any() else np.median(pts[:, 1:3], axis=0)
FACES = {a: seg_face(a, b) for a, b, k in SEGS}
FACE_H = float(np.median(pts[:, 3]))                       # landmark face height in source px
LIGHT = PL.LOOK == "light"
BS = PR["board"]["face_h"] / FACE_H                       # board: scale so the face is face_h px tall
FACE_B = tuple(PR["board"].get("face_centre", (0, 0)))
CBASE = PR["closeup"]["face_h"] / FACE_H                  # close-up zoom 1.0: face this tall
CMIN = OH / SH                                            # the crop must fit the source height

# ---------- static layers
def make_bg():
    yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
    C = PR['canvas']; hx = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    bg = np.zeros((OH, OW, 3), np.float32) + hx(C['base'])
    g = np.exp(-(((xx - 540) / 620) ** 2 + ((yy - 640) / 560) ** 2))             # brand glow behind the graphics
    bg += g[..., None] * hx(C['glow']) * C['glow_strength']
    g2 = np.exp(-(((xx - 540) / 900) ** 2 + ((yy - 1500) / 420) ** 2))
    bg += g2[..., None] * hx(C['glow']) * 0.12
    dots = np.zeros((OH, OW), np.float32)
    for y in range(15, OH, 30):
        for x in range(15, OW, 30):
            cv2.circle(dots, (x, y), 2, 1.0, -1, cv2.LINE_AA)
    bg += dots[..., None] * 18 * (0.55 + 0.45 * np.exp(-((yy - 700) / 900) ** 2))[..., None]
    vig = 1 - 0.35 * np.clip(((xx - 540) / 700) ** 2 + ((yy - 900) / 1300) ** 2, 0, 1)
    return np.clip(bg * vig[..., None], 0, 255)

def rounded_mask():
    m = np.zeros((OH * 4, OW * 4), np.uint8)       # 4x supersampled for clean corners
    r = WR * 4
    cv2.rectangle(m, (WX0 * 4 + r, WY * 4), (WX1 * 4 - r, OH * 4 + 10), 255, -1)
    cv2.rectangle(m, (WX0 * 4, WY * 4 + r), (WX1 * 4, OH * 4 + 10), 255, -1)
    cv2.circle(m, (WX0 * 4 + r, WY * 4 + r), r, 255, -1, cv2.LINE_AA)
    cv2.circle(m, (WX1 * 4 - r, WY * 4 + r), r, 255, -1, cv2.LINE_AA)
    return cv2.resize(m, (OW, OH), interpolation=cv2.INTER_AREA).astype(np.float32) / 255

if LIGHT:
    from light import Light
    LOOK = Light(PL, PR, pts, FACES, (SW, SH), HERE)
BG = None if LIGHT else make_bg()
WIN = rounded_mask()
RIM = np.clip(WIN - cv2.erode(WIN, np.ones((3, 3), np.uint8)), 0, 1)            # 1-2 px light edge
RIM *= np.clip(1 - (np.arange(OH)[:, None] - WY) / 260, 0.15, 1)                 # brightest along the top
WSHADOW = cv2.GaussianBlur(WIN, (0, 0), 28)

SEG = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
    base_options=BaseOptions(model_asset_path=os.path.join(MODELS, "selfie_multiclass.tflite")),
    running_mode=vision.RunningMode.VIDEO, output_confidence_masks=True))

def guided(I, p, r=6, eps=2e-3):
    bf = lambda x: cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1))
    mI, mp_ = bf(I), bf(p)
    a = (bf(I * p) - mI * mp_) / (bf(I * I) - mI * mI + eps)
    return bf(a) * I + bf(mp_ - a * mI)

TS = 0
class Board:
    def __init__(self): self.prev = None
    def frame(self, src, n, a):
        fx, fy = FACES[a]
        sm = cv2.resize(src, (round(SW * BS), round(SH * BS)), interpolation=cv2.INTER_AREA)
        ox, oy = round(FACE_B[0] - fx * BS), round(FACE_B[1] - fy * BS)
        layer = np.zeros((OH, OW, 3), np.float32); cov = np.zeros((OH, OW), np.float32)
        x0, y0 = max(0, ox), max(0, oy); x1, y1 = min(OW, ox + sm.shape[1]), min(OH, oy + sm.shape[0])
        layer[y0:y1, x0:x1] = sm[y0 - oy:y1 - oy, x0 - ox:x1 - ox]; cov[y0:y1, x0:x1] = 1
        # person matte on the placed frame (only the band around the window top matters)
        band = layer[1000:OH].astype(np.uint8)
        global TS
        TS += 40
        r = SEG.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(band)), TS)
        fg = 1 - r.confidence_masks[0].numpy_view().reshape(band.shape[:2])
        fg = np.clip((fg - 0.3) / 0.45, 0, 1).astype(np.float32)
        g = cv2.cvtColor(band, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
        fg = np.clip(guided(g, fg), 0, 1)
        if self.prev is not None and self.prev.shape == fg.shape: fg = 0.6 * fg + 0.4 * self.prev
        self.prev = fg
        matte = np.zeros((OH, OW), np.float32); matte[1000:] = fg; matte *= cov
        out = BG.copy()
        out *= (1 - 0.55 * WSHADOW)[..., None]
        head = matte * (1 - WIN)
        out *= (1 - 0.5 * cv2.GaussianBlur(np.roll(head, 14, 0), (0, 0), 16))[..., None]   # soft shadow under the breakout
        w = WIN * cov
        out = out * (1 - w[..., None]) + layer * w[..., None]
        hide = np.clip(matte * 1.6, 0, 1)                    # no window edge or rim across the face
        out += RIM[..., None] * 60 * (1 - hide[..., None])
        edge = hide * ((WIN > 0) & (WIN < 1) | (RIM > 0))
        out = out * (1 - edge[..., None]) + layer * edge[..., None]
        out = out * (1 - head[..., None]) + layer * head[..., None]
        return out

def closeup(src, n, a, b):
    fx, fy = FACES[a]
    t = n / FPS
    s, ev = ZOOMS.get(a, (1.0, []))
    ev = list(ev)
    for t0, d, tgt in ev:                      # eased (in-out cubic) steps from the current scale
        p = min(1.0, max(0.0, (t - t0) / d))
        p = 4 * p ** 3 if p < .5 else 1 - (-2 * p + 2) ** 3 / 2
        s = s + (tgt - s) * p
    s = max(CMIN, s * CBASE)
    cw, ch = OW / s, OH / s
    cx = np.clip(fx, cw / 2, SW - cw / 2)
    cy = np.clip(fy + PR['closeup']['face_below_centre'] * ch, ch / 2, SH - ch / 2)      # face sits a bit above centre
    M = np.float32([[s, 0, OW / 2 - cx * s], [0, s, OH / 2 - cy * s]])
    return cv2.warpAffine(src, M, (OW, OH), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)

def overlay(out, n):
    p = os.path.join(HERE, OVDIR, f"o{n:05d}.png")
    o = cv2.imread(p, cv2.IMREAD_UNCHANGED)
    if o is None: return out
    rgb = o[..., 2::-1].astype(np.float32); al = o[..., 3:4].astype(np.float32) / 255
    return out * (1 - al) + rgb * al

def decode(ss=None, frames=None):
    # -an: the source audio can run past the last video frame and keep this reader alive.
    # -frames:v: stop after the frames we will actually read.
    args = [FF, "-v", "error"] + (["-ss", f"{ss:.3f}"] if ss is not None else []) + ["-i", SRC, "-an"] + (["-frames:v", str(frames)] if frames else []) + \
        ["-vf", "scale=in_range=tv:out_range=full,format=rgb24", "-f", "rawvideo", "-"]
    return subprocess.Popen(args, stdout=subprocess.PIPE)

def close_reader(rd):
    """Close the raw-video pipe, then kill ffmpeg if it is still blocked after the frames we needed."""
    try:
        if rd.stdout and not rd.stdout.closed: rd.stdout.close()
    except Exception:
        pass
    try:
        return rd.wait(timeout=15)
    except subprocess.TimeoutExpired:
        rd.kill()
        return rd.wait(timeout=5)

def compose(src, n, board):
    if LIGHT: return np.clip(LOOK.frame(src, n, os.path.join(HERE, OVDIR)) + 0.5, 0, 255).astype(np.uint8)
    a, b, k = seg_at(n / FPS)
    out = board.frame(src, n, a) if k == "B" else closeup(src, n, a, b)
    out = overlay(out, n)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)

OVDIR = "ov"
if __name__ == "__main__":
    import sys
    from pathlib import Path as _P
    sys.path += [str(d / "engine") for d in _P(__file__).resolve().parents if (d / "engine" / "heavy.py").exists()][:1]
    from heavy import guard; guard()                  # one heavy job at a time (engine/heavy.py)
    mode = sys.argv[2]
    if mode == "test": OVDIR = "test"
    if mode == "test":
        os.makedirs(os.path.join(HERE, "test"), exist_ok=True)
        for f in map(int, sys.argv[3:]):
            rd = decode(ss=f / FPS, frames=1)
            try:
                raw = rd.stdout.read(SW * SH * 3)
            finally:
                close_reader(rd)
            if len(raw) < SW * SH * 3: sys.exit(f"could not read source frame {f}")
            src = np.frombuffer(raw, np.uint8).reshape(SH, SW, 3)
            out = compose(src, f, Board())
            cv2.imwrite(os.path.join(HERE, "test", f"c{f:05d}.jpg"), out[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
            print("test", f)
    else:
        dst = sys.argv[3]
        rd = decode(frames=N)
        wr = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-",
            "-i", SRC, "-map", "0:v", "-map", "1:a", "-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "pcm_s16le", "-shortest", dst], stdin=subprocess.PIPE)
        board = Board(); n_read = 0; wcode = 1
        try:
            for n in range(N):
                buf = rd.stdout.read(SW * SH * 3)
                if len(buf) < SW * SH * 3: break
                n_read += 1
                src = np.frombuffer(buf, np.uint8).reshape(SH, SW, 3)
                wr.stdin.write(compose(src, n, board).tobytes())
                if n % 100 == 0: print("frame", n, flush=True)
        finally:
            try: wr.stdin.close()
            except Exception: pass
            wcode = wr.wait()
            close_reader(rd)
        if n_read != N: sys.exit(f"source reader ended after {n_read} frames, expected {N}")
        if wcode: sys.exit(f"ffmpeg writer failed ({wcode})")
        print("done", dst)
