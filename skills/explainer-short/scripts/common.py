"""Shared paths and loaders for the explainer-short skill. Everything resolves from this skill folder."""
import os, json, importlib.util
SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(SCRIPTS)
MODELS = os.path.join(SKILL, "assets", "models")
FONTS = os.path.join(SKILL, "assets", "fonts")
TEMPLATES = {"dark": os.path.join(SKILL, "templates", "overlay.tpl.html"), "light": os.path.join(SKILL, "templates", "overlay.light.tpl.html")}

def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()
FF = ffmpeg()

def load_plan(proj):
    """<proj>/plan.py: SRC, FPS, N, SEGS, and optionally LOOK ("dark" | "light"), OUT, PHRASES, ZOOMS, CENSOR,
    WORD_FIXES, and for the light look MORPHS and CAPTIONS."""
    spec = importlib.util.spec_from_file_location("plan", os.path.join(proj, "plan.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if not hasattr(m, "seg_at"):
        def seg_at(t, S=m.SEGS):
            for a, b, k in S:
                if a <= t < b: return a, b, k
            return S[-1]
        m.seg_at = seg_at
    for k, v in (("PHRASES", []), ("ZOOMS", {}), ("CENSOR", {}), ("WORD_FIXES", []), ("LOOK", "dark"), ("CAPTIONS", ""), ("MORPHS", None), ("OUT", os.path.join(proj, "out"))):
        if not hasattr(m, k): setattr(m, k, v)
    if m.LOOK not in TEMPLATES: raise SystemExit(f'plan.py: LOOK must be "dark" or "light", not {m.LOOK!r}')
    if m.MORPHS is None:                       # light look: the card grows into the close-up, with a hard cut every third time
        turns = [b[0] for a, b in zip(m.SEGS, m.SEGS[1:]) if a[2] != b[2]]
        m.MORPHS = [t for i, t in enumerate(turns, 1) if i % 3]
    return m

def preset(plan):
    return json.load(open(os.path.join(SKILL, "config.json")))[plan.LOOK]

def probe(src):
    """(width, height, fps, frame count) of a video."""
    import cv2
    c = cv2.VideoCapture(src)
    w, h, fps, n = int(c.get(3)), int(c.get(4)), c.get(5), int(c.get(7)); c.release()
    return w, h, fps, n
