#!/usr/bin/env python3
"""Transcribe a talking-head video word by word, snapped to the actual voice.

usage: transcribe.py <video> [--prompt "spelling hints"] [--out work_dir]

Writes <work>/<stem>.words.json  ([{"w","s","e"}], source seconds)
   and <work>/<stem>.transcript.txt  (readable, with [pause] markers and timestamps)
"""
import argparse, json, subprocess, sys
from pathlib import Path

import numpy as np

SR = 48000
FRAME = 480  # 10 ms


def load_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def voiced(x):
    """bool per 10 ms frame: is this voice? (18 dB over the room tone)"""
    n = len(x) // FRAME
    db = 20 * np.log10(np.sqrt((x[:n * FRAME].reshape(n, FRAME) ** 2).mean(1)) + 1e-9)
    return db > np.clip(np.percentile(db, 10) + 18, -50, -35)


def level(x):
    """dB above the room tone per 10 ms frame (more sensitive than voiced(): keeps soft consonants)."""
    n = len(x) // FRAME
    db = 20 * np.log10(np.sqrt((x[:n * FRAME].reshape(n, FRAME) ** 2).mean(1)) + 1e-9)
    return db - np.percentile(db, 10)


def snap(words, v):
    """Pull Whisper's word edges onto the voice: no stretched starts, no clipped ends."""
    n = len(v)
    for i, w in enumerate(words):
        a, b = int(w["s"] * 100), int(w["e"] * 100)
        # start: first voiced frame after the last 150 ms+ silence inside the word
        run, start = 0, a
        for f in range(a, min(b, n)):
            if not v[f]:
                run += 1
            else:
                if run >= 15:
                    start = f
                run = 0
        while start < min(b, n) and not v[start]:
            start += 1
        if start >= b:
            start = a
        # end: last voiced frame before the next word, up to 300 ms past Whisper's end
        nxt = int(words[i + 1]["s"] * 100) if i + 1 < len(words) else n
        lim = min(b + 30, nxt, n)
        end = b
        for f in range(max(a, b - 30), lim):
            if v[f]:
                end = f + 1
        w["s"] = round(max(0, start / 100 - 0.03), 3)
        w["e"] = round(max(w["s"] + 0.05, end / 100 + 0.04), 3)
    for i in range(len(words) - 1):  # never overlap the next word
        words[i]["e"] = min(words[i]["e"], max(words[i + 1]["s"], words[i]["s"] + 0.05))
    return words


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    src = Path(a.video).expanduser().resolve()
    work = Path(a.out) if a.out else src.parent / "work"
    work.mkdir(parents=True, exist_ok=True)

    import mlx_whisper
    r = mlx_whisper.transcribe(str(src), path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
                               word_timestamps=True, language="en", condition_on_previous_text=False,
                               initial_prompt=a.prompt or None)
    words = [{"w": w["word"].strip(), "s": float(w["start"]), "e": float(w["end"])}
             for seg in r["segments"] for w in seg.get("words", []) if w["word"].strip()]
    words = snap(words, voiced(load_audio(src)))

    (work / f"{src.stem}.words.json").write_text(json.dumps(words, indent=0))
    lines, cur, t0 = [], [], None
    for i, w in enumerate(words):
        if t0 is None:
            t0 = w["s"]
        cur.append(w["w"])
        gap = words[i + 1]["s"] - w["e"] if i + 1 < len(words) else 99
        if gap > 0.6 or w["w"][-1:] in ".?!":
            lines.append(f"[{t0:7.2f}-{w['e']:7.2f}] {' '.join(cur)}" + (f"   [pause {gap:.1f}s]" if 0.6 < gap < 99 else ""))
            cur, t0 = [], None
    (work / f"{src.stem}.transcript.txt").write_text("\n".join(lines) + "\n")
    print(work / f"{src.stem}.transcript.txt")
    print("\n".join(lines))


if __name__ == "__main__":
    from heavy import guard; guard()                  # one heavy job at a time
    sys.exit(main())
