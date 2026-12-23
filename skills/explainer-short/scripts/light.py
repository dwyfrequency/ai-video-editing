"""The light look: pale canvas, the speaker in a floating card with the head above its top edge, and a card that grows into the
close-up instead of cutting. Used by composite.py when plan.py says LOOK = "light"."""
import os, json, numpy as np, cv2, mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
from common import MODELS

OW, OH = 1080, 1920
yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
rgb = lambda h: np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], np.float32)

def ease(p):                                   # in-out, quartic
    p = min(1.0, max(0.0, p)); return 8 * p ** 4 if p < .5 else 1 - (-2 * p + 2) ** 4 / 2

def rounded(x0, y0, x1, y1, r):                # anti-aliased rounded rectangle at sub-pixel positions
    dx = np.abs(xx + .5 - (x0 + x1) / 2) - (x1 - x0) / 2 + r; dy = np.abs(yy + .5 - (y0 + y1) / 2) - (y1 - y0) / 2 + r
    return np.clip(.5 - (np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - r), 0, 1)

def soft(m, s):                                # wide blur, done small
    small = cv2.GaussianBlur(cv2.resize(m, (270, 480), interpolation=cv2.INTER_AREA), (0, 0), s / 4)
    return cv2.resize(small, (OW, OH), interpolation=cv2.INTER_LINEAR)

def over(out, png, alpha=1.0):
    a = png[..., 3:4].astype(np.float32) / 255 * alpha
    return out * (1 - a) + png[..., 2::-1].astype(np.float32) * a

class Light:
    def __init__(self, plan, cfg, pts, faces, size, work):
        self.P, self.C, self.F, self.work = plan, cfg, faces, work
        self.sw, self.sh = size; self.fh = float(np.median(pts[:, 3])); self.fps = plan.FPS
        W = cfg["window"]; self.card = np.array([W["x0"], W["top"], W["x1"], W["bottom"], W["radius"]], float)
        most = cfg["board"]["face_h_max"]                                        # phone selfies: a narrower card, not a bigger face
        if (W["x1"] - W["x0"]) / self.sw * self.fh > most:
            half = self.sw * most / self.fh / 2; self.card[0], self.card[2] = 540 - half, 540 + half
        g = np.clip(1 - np.hypot((xx - 540) / 1150, (yy - 560) / 1500), 0, 1)[..., None]
        self.bg = rgb(cfg["canvas"]["edge"]) * (1 - g) + rgb(cfg["canvas"]["centre"]) * g
        self.bg += np.random.default_rng(1).normal(0, .8, (OH, OW, 1))          # fine grain, so the gradient never bands
        self.move = cfg["move"]; self.morphs = set(plan.MORPHS)
        f = np.arange(plan.N + 1); self.track = np.interp(f, pts[:, 0], pts[:, 1])
        self.caps = json.load(open(os.path.join(work, "captions.json")))
        self.seg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
            base_options=BaseOptions(model_asset_path=os.path.join(MODELS, "selfie_multiclass.tflite")),
            running_mode=vision.RunningMode.VIDEO, output_confidence_masks=True))
        self.ts, self.prev, self.prev_seg = 0, None, None

    # ---- where the picture sits: (scale, x of the face, y of the face) on the canvas
    def board(self, a, t):
        x0, y0, x1, y1, _ = self.card; fx, fy = self.F[a]
        s = max(self.C["board"]["face_h"] / self.fh, (x1 - x0) / self.sw)
        base = self.C["board"]["head_top"] + .9 * s * self.fh                    # hair stays under the caption at any scale
        s *= 1 + .035 * min(1, (t - a) / 5)
        s = max(s, (y1 - base) / max(1, self.sh - fy))                           # the picture always reaches the bottom of the card
        return np.array([s, np.clip(540, x1 - (self.sw - fx) * s, x0 + fx * s), base])
    def close(self, a, t):
        z, steps = self.P.ZOOMS.get(a, (1.0, [(a + .2, .8, 1.14)])); k = z
        for t0, d, target in steps: k = k + (target - k) * ease((t - t0) / d)
        s = max(OH / self.sh, OW / self.sw, self.C["closeup"]["face_h"] / self.fh * (k + .012 * (t - a)))
        fx, fy = self.F[a]
        cx = np.clip(fx, OW / 2 / s, self.sw - OW / 2 / s)
        cy = np.clip(fy + self.C["closeup"]["face_below_centre"] * OH / s, OH / 2 / s, self.sh - OH / 2 / s)
        return np.array([s, OW / 2 + (fx - cx) * s, OH / 2 + (fy - cy) * s])
    def state(self, n):
        """-> time, placement, the source point it is anchored on, and q: 0 = card, 1 = full frame."""
        t = n / self.fps + 1e-6; S = self.P.SEGS; i = [j for j, s in enumerate(S) if s[0] <= t][-1]
        a, _, k = S[i]; q = float(k == "C"); at = self.close if k == "C" else self.board
        cur, F = at(a, t), np.array(self.F[a])
        if a in self.morphs and t - a < self.move:
            p = ease((t - a + .5 / self.fps) / self.move); pa = S[i - 1][0]
            old = (self.board if k == "C" else self.close)(pa, t); F = np.array(self.F[pa]) * (1 - p) + F * p
            cur = np.r_[np.exp(np.log(old[0]) * (1 - p) + np.log(cur[0]) * p), old[1:] * (1 - p) + cur[1:] * p]
            q = p if k == "C" else 1 - p
        return t, cur, F, q

    # ---- person cut-out, in a square of the source around the head
    def matte(self, src, a):
        side = int(min(self.sh, self.sw, 4 * self.fh)); fx, fy = self.F[a]
        x0 = int(np.clip(fx - side / 2, 0, self.sw - side)); up = min(.8 * side, max(.45 * side, 1.25 * self.fh))   # always room for the hair
        y0 = int(np.clip(fy - up, 0, self.sh - side))
        z = min(1.0, 900 / side); crop = cv2.resize(src[y0:y0 + side, x0:x0 + side], None, fx=z, fy=z, interpolation=cv2.INTER_AREA)
        self.ts += 40
        r = self.seg.segment_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(crop)), self.ts)
        fg = np.clip((1 - r.confidence_masks[0].numpy_view().reshape(crop.shape[:2]) - .35) / .4, 0, 1).astype(np.float32)
        I = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255      # guided filter: the edge follows the hair
        bf = lambda v: cv2.boxFilter(v, -1, (13, 13)); mi, mg = bf(I), bf(fg)
        k = (bf(I * fg) - mi * mg) / (bf(I * I) - mi * mi + 2e-3); fg = np.clip(bf(k) * I + bf(mg - k * mi), 0, 1)
        if self.prev is not None and self.prev_seg == a and self.prev.shape == fg.shape: fg = .65 * fg + .35 * self.prev
        self.prev, self.prev_seg = fg, a
        return fg, x0, y0, z

    def core(self, src, cut, gfx, n, nf):
        t, (s, px, py), F, q = self.state(nf)
        w = self.card * (1 - q) + np.array([0, 0, OW, OH, 0.]) * q
        if 0 < q < 1:                                                          # keep the picture covering the growing card
            s = max(s, (w[2] - w[0]) / self.sw, (w[3] - w[1]) / self.sh)
            px = np.clip(px, w[2] - (self.sw - F[0]) * s, w[0] + F[0] * s); py = max(py, w[3] - (self.sh - F[1]) * s)
        M = np.float32([[s, 0, px - F[0] * s], [0, s, py - F[1] * s]]); pic, m = src, M
        if s < .5: pic = cv2.resize(src, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA); m = M.copy(); m[:, :2] *= 2
        L = np.clip(cv2.warpAffine(pic, m, (OW, OH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), 0, 255).astype(np.float32)
        if q >= .999: return L * (1 - .22 * soft((np.abs(yy - 1300) < 150).astype(np.float32), 90)[..., None])   # shade behind the caption
        fg, cx, cy, z = cut
        head = cv2.warpAffine(fg, np.float32([[s / z, 0, M[0, 2] + cx * s], [0, s / z, M[1, 2] + cy * s]]), (OW, OH))
        hx = px + (self.track[min(n, len(self.track) - 1)] - F[0]) * s; reach = .97 * self.fh * s
        head = np.clip((head - .3) / .55, 0, 1) * (yy < w[1] + w[4]) * np.clip((reach - np.abs(xx - hx)) / 14, 0, 1)
        top = int(max(1, w[1])); cnt, lab = cv2.connectedComponents((head[:top] > .12).astype(np.uint8))         # a raised hand never pokes out
        if cnt > 2:
            c = np.bincount(lab[:, int(max(0, hx - 70)):int(min(OW, hx + 70))].ravel(), minlength=cnt); c[0] = 0
            head[:top] *= cv2.dilate((lab == c.argmax()).astype(np.uint8), np.ones((7, 7), np.uint8))
        out = self.bg.copy() if gfx is None else self.bg * (1 - gfx[..., 3:]) + gfx[..., :3]
        W = rounded(*w); sh = np.roll(soft(np.maximum(W, head), 34), 22, 0); sh[:22] = 0
        out *= (1 - .34 * sh * (1 - q))[..., None]
        al = (1 - (1 - W) * (1 - head))[..., None]
        return out * (1 - al) + L * al

    def graphics(self, d, n):
        """Average of the sub-frames render_overlay.js wrote for this frame: that is the motion blur."""
        tot, k = np.zeros((OH, OW, 4), np.float32), 0
        while True:
            p = cv2.imread(os.path.join(d, f"o{n:05d}.png" if k == 0 else f"s{n:05d}_{k}.png"), cv2.IMREAD_UNCHANGED)
            if p is None: return tot / k if k else None
            p = p.astype(np.float32); a = p[..., 3:] / 255; tot += np.concatenate([p[..., 2::-1] * a, a], -1); k += 1

    def frame(self, src, n, d):
        t, _, _, q = self.state(n); a = [s[0] for s in self.P.SEGS if s[0] <= t][-1]
        cut = None if q >= .999 else self.matte(src, a); gfx = None if q >= .999 else self.graphics(d, n)
        if 0 < q < .999:                                                       # 180 degree shutter while the card moves
            y0, y1 = self.state(n)[1][2], self.state(n + .5)[1][2]; K = int(np.clip(abs(y1 - y0) / 5 + 6, 8, 24))
            out = sum(self.core(src, cut, gfx, n, n + k / K * .5) for k in range(K)) / K
        else: out = self.core(src, cut, gfx, n, n)
        on = [i for i, c in enumerate(self.caps) if c[0] <= n / self.fps + 1e-4 < c[1]][-1:]
        for i in on:                                                           # dark on the board, white on the close-up
            for name, al in (("b", 1 - min(1, q / .13)), ("c", min(1, max(0, (q - .45) / .25)))):
                if al <= 0: continue
                c = cv2.imread(os.path.join(self.work, "caps", f"{name}{i}.png"), cv2.IMREAD_UNCHANGED)
                if c is not None: out[900:1400] = over(out[900:1400], c, al)
        return out
