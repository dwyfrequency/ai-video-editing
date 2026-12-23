"""face.py <proj>: face landmarks every 2nd frame of the source -> <proj>/work/face.json {n, pts: [frame, cx, cy, h]} in source px."""
import sys, os, subprocess, numpy as np, json, mediapipe as mp
from mediapipe.tasks.python import vision, BaseOptions
from common import load_plan, probe, MODELS, FF
proj = os.path.abspath(sys.argv[1]); PL = load_plan(proj); SW, SH = probe(PL.SRC)[:2]
lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(
    model_asset_path=os.path.join(MODELS, "face_landmarker.task")), num_faces=1, running_mode=vision.RunningMode.VIDEO))
W, H = 1920, round(1920 * SH / SW / 2) * 2
rd = subprocess.Popen([FF, "-v", "error", "-i", PL.SRC, "-vf", f"scale={W}:{H},format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
out = []; n = 0
while True:
    b = rd.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    if n % 2 == 0:
        r = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(b, np.uint8).reshape(H, W, 3).copy()), int(n * 1000 / PL.FPS))
        if r.face_landmarks:
            p = np.array([[q.x, q.y] for q in r.face_landmarks[0]]); x0, y0 = p.min(0); x1, y1 = p.max(0)
            out.append([n, (x0 + x1) / 2 * SW, (y0 + y1) / 2 * SH, (y1 - y0) * SH])
        else: out.append([n, None, None, None])
    n += 1
os.makedirs(os.path.join(proj, "work"), exist_ok=True)
json.dump({"n": n, "pts": out}, open(os.path.join(proj, "work", "face.json"), "w"))
if not any(o[1] is not None for o in out):
    sys.exit("no face found: this style needs one speaker, face clearly visible (see SKILL.md, step 1)")
ok = np.array([o[1:] for o in out if o[1] is not None])
print(n, "frames, face found in", len(ok), "of", len(out), "; median face height", round(float(np.median(ok[:, 2]))), "px")
