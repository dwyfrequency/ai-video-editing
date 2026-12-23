#!/usr/bin/env python3
"""Watch a reference reel so Claude can study how it is edited.

Usage:
  python watch.py URL_OR_FILE --out DIR [--every 3] [--scene 0.3] [--no-transcript]

Writes into DIR:
  video.*          the downloaded reel (public links only; no logins or cookies are used)
  frames/NNNN.jpg  a still at every cut and at least every --every seconds, timestamp burned in
  sheets/sheet_NN.jpg  those stills tiled 4 x 3, in order
  cuts.json        the time of every hard cut, plus shot count and average shot length
  transcript.txt   what is said, with [mm:ss.s] per line (faster-whisper, local)
  MANIFEST.md      duration, cut rhythm, which sheet covers which seconds, and the transcript

Then read MANIFEST.md and look at every sheet (see SKILL.md for the breakdown to write).
Needs ffmpeg, Pillow and yt-dlp (for links); faster-whisper or mlx-whisper for the transcript.
"""
import argparse, glob, json, os, re, shutil, subprocess, sys


def find(name, env, extra):
    for c in (os.environ.get(env), shutil.which(name), *[os.path.expanduser(x) for x in extra]):
        if c and os.path.exists(c):
            return c
    return None


FF = find("ffmpeg", "FFMPEG", [])
YTDLP = find("yt-dlp", "YTDLP", [])
FONT = next((f for f in ["/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf",
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"] if os.path.exists(f)), None)


def duration(path):
    err = subprocess.run([FF, "-hide_banner", "-i", path], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def times_from_showinfo(stderr):
    return [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", stderr)]


def stamp(frames, times):
    """Write each still's time in its corner (Pillow, because many ffmpeg builds have no drawtext)."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(FONT, 22) if FONT else ImageFont.load_default()
    for f, t in zip(frames, times):
        im = Image.open(f).convert("RGB")
        d = ImageDraw.Draw(im)
        text = f"{int(t // 60):02d}:{t % 60:04.1f}"
        d.rectangle([4, 4, 12 + d.textlength(text, font=font), 34], fill="black")
        d.text((8, 7), text, font=font, fill="white")
        im.save(f, quality=88)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=float, default=3.0); ap.add_argument("--scene", type=float, default=0.3)
    ap.add_argument("--no-transcript", action="store_true")
    a = ap.parse_args()
    if not FF:
        sys.exit("ffmpeg not found: brew install ffmpeg, or set FFMPEG")
    os.makedirs(a.out, exist_ok=True)

    src = a.src
    if re.match(r"https?://", src):
        if not YTDLP:
            sys.exit("yt-dlp not found: brew install yt-dlp, or set YTDLP")
        tmpl = os.path.join(a.out, "video.%(ext)s")
        r = subprocess.run([YTDLP, "--no-playlist", "-f", "bv*[height<=1920]+ba/b", "--merge-output-format", "mp4",
                            "--ffmpeg-location", os.path.dirname(FF), "-o", tmpl, src], capture_output=True, text=True)
        got = glob.glob(os.path.join(a.out, "video.*"))
        if r.returncode != 0 or not got:
            sys.exit("Download failed (private, removed, or needs a login; we never use logins):\n" + r.stderr[-800:])
        src = got[0]
        open(os.path.join(a.out, "SOURCE.txt"), "w").write(a.src + "\n")
    dur = duration(src)

    # 1. Hard cuts.
    r = subprocess.run([FF, "-hide_banner", "-nostdin", "-i", src, "-an", "-vf",
                        f"select='gt(scene,{a.scene})',showinfo", "-f", "null", "-"], capture_output=True, text=True)
    cuts = times_from_showinfo(r.stderr)
    shots = len(cuts) + 1
    cuts_info = {"duration": round(dur, 2), "cuts": cuts, "shots": shots,
                 "avg_shot_s": round(dur / shots, 2) if shots else None,
                 "cuts_in_first_3s": sum(1 for c in cuts if c < 3)}
    json.dump(cuts_info, open(os.path.join(a.out, "cuts.json"), "w"), indent=1)

    # 2. Stills at every cut and at least every N seconds, timestamp burned in.
    fdir = os.path.join(a.out, "frames"); shutil.rmtree(fdir, ignore_errors=True); os.makedirs(fdir)
    sel = f"select='isnan(prev_selected_t)+gt(scene,{a.scene})+gte(t-prev_selected_t,{a.every})'"
    r = subprocess.run([FF, "-hide_banner", "-nostdin", "-y", "-i", src, "-an", "-vf",
                        f"{sel},showinfo,scale=360:-2", "-fps_mode", "vfr", "-q:v", "3",
                        os.path.join(fdir, "%04d.jpg")], capture_output=True, text=True)
    ftimes = times_from_showinfo(r.stderr)
    frames = sorted(glob.glob(os.path.join(fdir, "*.jpg")))
    if not frames:
        sys.exit("no frames could be read:\n" + r.stderr[-800:])
    stamp(frames, ftimes)

    # 3. Contact sheets, 12 stills each.
    sdir = os.path.join(a.out, "sheets"); shutil.rmtree(sdir, ignore_errors=True); os.makedirs(sdir)
    subprocess.run([FF, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-start_number", "1", "-i",
                    os.path.join(fdir, "%04d.jpg"), "-vf", "tile=4x3:padding=4:color=white", "-q:v", "3",
                    os.path.join(sdir, "sheet_%02d.jpg")], check=True)
    sheets = sorted(glob.glob(os.path.join(sdir, "*.jpg")))

    # 4. Transcript.
    lines = []
    if not a.no_transcript:
        try:
            import numpy as np
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                WhisperModel = None
            model_path = os.environ.get("WHISPER_MODEL", "small.en")
            raw = subprocess.run([FF, "-v", "error", "-nostdin", "-i", src, "-vn", "-ac", "1", "-ar", "16000",
                                  "-f", "f32le", "-"], capture_output=True, check=True).stdout
            audio = np.frombuffer(raw, np.float32)
            if WhisperModel:
                segs = [(s.start, s.text) for s in WhisperModel(model_path, compute_type="int8").transcribe(
                    audio, language="en", vad_filter=True)[0]]
            else:  # this repo's venv: mlx-whisper
                import mlx_whisper
                r = mlx_whisper.transcribe(audio, language="en", path_or_hf_repo=os.environ.get(
                    "WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo"))
                segs = [(s["start"], s["text"]) for s in r["segments"]]
            for start, text in segs:
                lines.append(f"[{int(start // 60):02d}:{start % 60:04.1f}] {text.strip()}")
        except Exception as e:  # no speech, no whisper: still useful without it
            lines.append(f"(no transcript: {e.__class__.__name__}: {e})")
        open(os.path.join(a.out, "transcript.txt"), "w").write("\n".join(lines) + "\n")

    # 5. Manifest.
    m = [f"# Reference: {a.src}", "",
         f"- Duration {dur:.1f} s, {shots} shots, average shot {cuts_info['avg_shot_s']} s, "
         f"{cuts_info['cuts_in_first_3s']} cuts in the first 3 s.",
         f"- Cuts at: {', '.join(f'{c:.1f}' for c in cuts) or 'none (one take)'}", "", "## Sheets (4 x 3, read left to right)"]
    for i, sh in enumerate(sheets):
        ts = ftimes[i * 12:(i + 1) * 12]
        span = f"{ts[0]:.1f}–{ts[-1]:.1f} s" if ts else ""
        m.append(f"- {os.path.relpath(sh, a.out)}: {span}")
    m += ["", "## Transcript", "", *lines] if lines else []
    open(os.path.join(a.out, "MANIFEST.md"), "w").write("\n".join(m) + "\n")
    print(json.dumps({"duration": round(dur, 1), "shots": shots, "frames": len(frames), "sheets": len(sheets),
                      "out": os.path.abspath(a.out)}))


if __name__ == "__main__":
    import sys
    from pathlib import Path as _P
    sys.path += [str(d / "engine") for d in _P(__file__).resolve().parents if (d / "engine" / "heavy.py").exists()][:1]
    from heavy import guard; guard()                  # one heavy job at a time (engine/heavy.py)
    main()
