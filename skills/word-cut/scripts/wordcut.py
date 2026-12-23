#!/usr/bin/env python3
"""Cut a raw talking-head recording by its words: drop false takes, fillers and dead air.

Usage:
  python wordcut.py RAW.mp4 --out DIR [--script SCRIPT.txt] [--gap 0.4] [--pad 0.25]
                    [--proxy] [--no-render] [--words words.json]

Writes into DIR:
  words.json     every word Whisper heard, with start/end seconds
  edl.json       the ranges kept (source seconds) and why anything was removed
  transcript.txt what the cut says, line by line
  report.md      what was removed: false takes, fillers, seconds of dead air
  cut.mp4        the cut at full quality (unless --no-render)
  cut_480p.mp4   a light proxy to watch or send (with --proxy)

Rules: last take wins; never cut into a word;
a pause keeps --pad seconds of air each side and is only cut when the jump removes --min-cut seconds or
more, so the cut stays calm (no machine-gun jump cuts). Mistakes and false takes are always removed.
Needs ffmpeg and faster-whisper or mlx-whisper.
"""
import argparse, difflib, json, os, re, shutil, subprocess, sys

FILLERS = {"um", "uh", "erm", "er", "ah", "hmm", "mm", "uhm"}


def find_ffmpeg():
    for c in (os.environ.get("FFMPEG"), shutil.which("ffmpeg")):
        if c and os.path.exists(c):
            return c
    sys.exit("ffmpeg not found: install it (brew install ffmpeg) or set FFMPEG=/path/to/ffmpeg")


def find_model():
    return os.environ.get("WHISPER_MODEL", "small.en")


def norm(t):
    return re.sub(r"[^a-z0-9']+", "", t.lower())


def transcribe(ff, src):
    import numpy as np
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        WhisperModel = None
    raw = subprocess.run([ff, "-v", "error", "-nostdin", "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.float32)
    words, prompt = [], "Um, uh, so, like, you know."  # the prompt keeps fillers in the text so they can be cut
    if WhisperModel:
        model = WhisperModel(find_model(), compute_type="int8")
        segs, _ = model.transcribe(audio, word_timestamps=True, language="en", vad_filter=False, initial_prompt=prompt)
        for si, s in enumerate(segs):
            for w in s.words or []:
                words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "seg": si})
    else:  # this repo's venv: mlx-whisper large-v3-turbo (downloaded by setup.sh)
        import mlx_whisper
        r = mlx_whisper.transcribe(audio, path_or_hf_repo=os.environ.get("WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo"),
                                   word_timestamps=True, language="en", initial_prompt=prompt)
        for si, s in enumerate(r["segments"]):
            for w in s.get("words", []):
                words.append({"w": w["word"].strip(), "s": round(w["start"], 3), "e": round(w["end"], 3), "seg": si})
    return words, len(audio) / 16000.0


def sentences(words):
    """Group words into takes: Whisper segments, split again on a pause of 1.2 s or more."""
    out, cur = [], []
    for i, w in enumerate(words):
        if cur and (w["seg"] != words[i - 1]["seg"] or w["s"] - words[i - 1]["e"] >= 1.2):
            out.append(cur)
            cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    return out


def toks(words, idx):
    return [norm(words[i]["w"]) for i in idx if norm(words[i]["w"]) and norm(words[i]["w"]) not in FILLERS]


def mark_false_takes(words, sents, script_lines):
    drop, why = set(), {}
    # 1. A restart inside one take: the same 3+ words said again within 12 words -> drop the first try.
    for idx in sents:
        t = [norm(words[i]["w"]) for i in idx]
        for a in range(len(t)):
            for b in range(a + 3, min(a + 13, len(t) - 2)):
                if t[a] and t[a:a + 3] == t[b:b + 3]:
                    for i in idx[a:b]:
                        if i not in drop:
                            drop.add(i); why[i] = "restart"
                    break
    # 2. A whole take said again later (within 120 s): keep the last one.
    for k, idx in enumerate(sents):
        a = toks(words, idx)
        if len(a) < 3:
            continue
        for later in sents[k + 1:]:
            if words[later[0]]["s"] - words[idx[-1]]["e"] > 120:
                break
            b = toks(words, later)
            same_start = len(b) >= 3 and a[:3] == b[:3]
            sim = difflib.SequenceMatcher(None, a, b[:len(a) + 3]).ratio()
            if same_start or sim >= 0.6:
                for i in idx:
                    drop.add(i); why[i] = "earlier take"
                break
    # 3. With a script: drop off-script chatter ("let me go again") that matches no script line.
    if script_lines:
        lines = [[norm(x) for x in l.split() if norm(x)] for l in script_lines]
        for idx in sents:
            a = toks(words, idx)
            if not a or all(i in drop for i in idx):
                continue
            best = max(difflib.SequenceMatcher(None, a, l).ratio() for l in lines) if lines else 1
            hits = sum(1 for x in a if any(x in l for l in lines)) / len(a)
            if best < 0.3 and hits < 0.5:
                for i in idx:
                    drop.add(i); why[i] = "off script"
    # 4. Fillers.
    for i, w in enumerate(words):
        if norm(w["w"]) in FILLERS and i not in drop:
            drop.add(i); why[i] = "filler"
    return drop, why


def keep_ranges(words, drop, gap, pad, dur, min_cut=0.4):
    """Kept words -> source ranges. A cut happens where words were dropped or the pause is >= gap.
    The cut keeps `pad` seconds of air each side but never reaches into a dropped word, and a cut that
    would remove less than `min_cut` seconds is skipped."""
    ranges, prev_i = [], None
    for i, w in enumerate(words):
        if i in drop:
            continue
        if prev_i is None:
            ranges.append([max(0.0, w["s"] - pad), w["e"]])
            prev_i = i
            continue
        p = words[prev_i]
        between = words[prev_i + 1:i]  # only dropped words sit here
        if not between and w["s"] - p["e"] < gap:
            ranges[-1][1] = w["e"]
        else:
            end = p["e"] + pad
            start = w["s"] - pad
            if between:
                end = min(end, max(p["e"], between[0]["s"] - 0.02))
                start = max(start, min(w["s"], between[-1]["e"] + 0.02))
            if start - end < min_cut:
                ranges[-1][1] = w["e"]  # too small to be worth a jump: keep it
            else:
                ranges[-1][1] = end
                ranges.append([start, w["e"]])
        prev_i = i
    if ranges:
        ranges[-1][1] = min(dur, ranges[-1][1] + pad)
    return [[round(a, 3), round(b, 3)] for a, b in ranges if b - a > 0.05]


def render(ff, src, ranges, out, height=None, crf=18, preset="medium"):
    parts, labels = [], []
    for i, (a, b) in enumerate(ranges):
        d = b - a
        parts.append(f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,"
                     f"afade=t=out:st={max(0, d - 0.012):.3f}:d=0.012[a{i}]")
        labels.append(f"[v{i}][a{i}]")
    graph = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(ranges)}:v=1:a=1[v][a]"
    if height:
        graph += f";[v]scale=-2:{height}[vs]"
    cmd = [ff, "-v", "error", "-y", "-nostdin", "-i", src, "-filter_complex", graph,
           "-map", "[vs]" if height else "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", str(crf), "-preset", preset,
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("--out", required=True)
    ap.add_argument("--script"); ap.add_argument("--words")
    ap.add_argument("--gap", type=float, default=0.4); ap.add_argument("--pad", type=float, default=0.25)
    ap.add_argument("--min-cut", type=float, default=0.4, help="skip any jump that removes less than this")
    ap.add_argument("--proxy", action="store_true"); ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    ff = find_ffmpeg()
    os.makedirs(a.out, exist_ok=True)
    if a.words:
        words = json.load(open(a.words)); dur = max(w["e"] for w in words) + 1
    else:
        words, dur = transcribe(ff, a.src)
        json.dump(words, open(os.path.join(a.out, "words.json"), "w"), indent=0)
    script_lines = []
    if a.script:
        txt = open(a.script).read()
        script_lines = [l.strip() for l in re.split(r"(?<=[.!?])\s+|\n+", txt) if len(l.split()) >= 3]
    sents = sentences(words)
    drop, why = mark_false_takes(words, sents, script_lines)
    ranges = keep_ranges(words, drop, a.gap, a.pad, dur, a.min_cut)
    kept_s = sum(b - s for s, b in ranges)
    removed = {}
    for i, r in why.items():
        removed.setdefault(r, []).append(i)
    edl = {"source": os.path.abspath(a.src), "source_seconds": round(dur, 2), "cut_seconds": round(kept_s, 2),
           "gap": a.gap, "pad": a.pad, "ranges": ranges,
           "removed": {r: [" ".join(words[i]["w"] for i in sorted(ix))] for r, ix in removed.items()}}
    json.dump(edl, open(os.path.join(a.out, "edl.json"), "w"), indent=1)
    kept_lines = []
    for idx in sents:
        k = [words[i]["w"] for i in idx if i not in drop]
        if k:
            kept_lines.append(f"[{words[idx[0]]['s']:7.2f}] " + " ".join(k))
    open(os.path.join(a.out, "transcript.txt"), "w").write("\n".join(kept_lines) + "\n")
    rep = [f"# Word cut: {os.path.basename(a.src)}", "",
           f"- Source {dur:.1f} s → cut {kept_s:.1f} s in {len(ranges)} pieces ({dur - kept_s:.1f} s removed).",
           f"- Pause rule: a pause keeps {a.pad} s of air each side of the words, and is only cut when that removes "
           f"at least {a.min_cut} s (so breaths under about {2 * a.pad + a.min_cut:.1f} s stay).", ""]
    for r, ix in removed.items():
        rep.append(f"## Removed: {r} ({len(ix)} words)")
        # show each removed stretch once
        stretch, last = [], None
        for i in sorted(ix):
            if last is not None and i != last + 1:
                rep.append(f"- {words[stretch[0]]['s']:.2f} s: " + " ".join(words[j]['w'] for j in stretch)); stretch = []
            stretch.append(i); last = i
        if stretch:
            rep.append(f"- {words[stretch[0]]['s']:.2f} s: " + " ".join(words[j]['w'] for j in stretch))
        rep.append("")
    rep.append("Check every 'earlier take' and 'off script' line above before trusting the cut.")
    open(os.path.join(a.out, "report.md"), "w").write("\n".join(rep) + "\n")
    if not a.no_render:
        render(ff, a.src, ranges, os.path.join(a.out, "cut.mp4"))
    if a.proxy:
        render(ff, a.src, ranges, os.path.join(a.out, "cut_480p.mp4"), height=480, crf=28, preset="veryfast")
    print(json.dumps({"source_s": round(dur, 1), "cut_s": round(kept_s, 1), "pieces": len(ranges),
                      "removed": {r: len(ix) for r, ix in removed.items()}, "out": os.path.abspath(a.out)}))


if __name__ == "__main__":
    import sys
    from pathlib import Path as _P
    sys.path += [str(d / "engine") for d in _P(__file__).resolve().parents if (d / "engine" / "heavy.py").exists()][:1]
    from heavy import guard; guard()                  # one heavy job at a time (engine/heavy.py)
    main()
