"""mine.py: find the reels inside a long recording and build their sources.

  mine.py transcribe <video> <dir>                 word-timed transcript (words.json, transcript.txt)
  mine.py find <dir> "first words" ["last words"]  exact in/out times of a line (every match)
  mine.py check <dir> <picks.json> [--write|--snap] validate every pick, print its script; --write fills script/total_s/joins,
                                                   --snap also moves each edge that lands on voice to the quiet spot
  mine.py build <video> <picks.json> <clips_dir> [slug ...] [--grade]
                                                   cut each pick into <clips_dir>/<slug>/source.mp4 (+ pick.json)

Run with the repo venv (mlx-whisper large-v3-turbo, downloaded by setup.sh). WHISPER_MODEL picks another model.
picks.json is a list of {"slug", "title_idea", "hook", "ranges": [[in, out], ...], "why", "score", "note"?}.
"""
import json, os, re, subprocess, sys, tempfile

FF = "ffmpeg"
# Optional light grade (--grade) for flat camera footage. Off by default: the source colour is kept.
GRADE = "eq=contrast=1.12:saturation=1.2:brightness=0.01,curves=preset=medium_contrast"

# First words a clip never starts on.
BAD_FIRST = {"and", "so", "but", "um", "uh", "like", "well", "okay", "ok", "right", "also", "basically", "actually",
             "honestly", "literally", "oftentimes", "because", "then", "now", "yeah", "anyway", "plus", "or"}
BAD_FIRST_2 = {("i", "mean"), ("you", "know"), ("so", "basically"), ("like", "even"), ("the", "thing")}
# Hedges that slow down the first 5-6 s: make the claim in a straight line.
HEDGES = ["usually", "oftentimes", "this is the way most people", "i think", "kind of", "sort of", "probably",
          "if you're wondering why", "the thing is"]
BAD_LAST = {"and", "so", "but", "or", "because", "like", "then", "the", "a", "to", "of", "okay", "right", "um", "uh"}
DANGLING = {"this", "that", "he", "she", "they", "it", "these", "those", "him", "them"}


def norm(t):
    return re.sub(r"[^a-z0-9%$']", "", t.lower())


def load_words(d):
    return json.load(open(os.path.join(d, "words.json")))


def fmt(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


# ---------------------------------------------------------------- transcribe
def transcribe(video, d):
    os.makedirs(d, exist_ok=True)
    wav = os.path.join(d, "audio16k.wav")
    if not os.path.exists(wav) or os.path.getmtime(wav) < os.path.getmtime(video):   # a rebuilt source needs fresh audio
        subprocess.run([FF, "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
    import mlx_whisper
    r = mlx_whisper.transcribe(wav, word_timestamps=True, language="en",
                               path_or_hf_repo=os.environ.get("WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo"))
    words, lines = [], []
    for s in r["segments"]:
        ws = [{"w": w["word"].strip(), "s": round(w["start"], 3), "e": round(w["end"], 3)} for w in s.get("words", [])]
        ws = [w for w in ws if w["w"]]
        if not ws:
            continue
        words += ws
        lines.append(f"[{fmt(ws[0]['s'])} {ws[0]['s']:8.2f}] " + " ".join(w["w"] for w in ws))
    json.dump(words, open(os.path.join(d, "words.json"), "w"))
    open(os.path.join(d, "transcript.txt"), "w").write("\n".join(lines) + "\n")
    json.dump({"video": os.path.abspath(video), "words": len(words),
               "duration": words[-1]["e"] if words else 0}, open(os.path.join(d, "meta.json"), "w"), indent=1)
    print(f"{len(words)} words, {len(lines)} lines -> {d}/transcript.txt")


# ---------------------------------------------------------------- find
def seq_matches(words, phrase):
    toks = [norm(t) for t in phrase.split() if norm(t)]
    n = [norm(w["w"]) for w in words]
    out = []
    for i in range(len(n) - len(toks) + 1):
        if n[i:i + len(toks)] == toks:
            out.append((i, i + len(toks) - 1))
    return out


def find(d, first, last=None):
    words = load_words(d)
    ctx = lambda i, j: " ".join(w["w"] for w in words[max(0, i - 4):i]) + " [" + \
        " ".join(w["w"] for w in words[i:j + 1]) + "] " + " ".join(w["w"] for w in words[j + 1:j + 5])
    fm = seq_matches(words, first)
    if not fm:
        print("no match for:", first); return
    for i, j in fm:
        gap_before = words[i]["s"] - words[i - 1]["e"] if i else 9
        print(f"IN  {words[i]['s']:.2f}  (silence before {gap_before:.2f} s)  {ctx(i, j)}")
    if last:
        for i, j in seq_matches(words, last):
            gap_after = words[j + 1]["s"] - words[j]["e"] if j + 1 < len(words) else 9
            print(f"OUT {words[j]['e']:.2f}  (silence after {gap_after:.2f} s)  {ctx(i, j)}")


# ---------------------------------------------------------------- check
def words_in(words, a, b):
    return [i for i, w in enumerate(words) if (w["s"] + w["e"]) / 2 >= a and (w["s"] + w["e"]) / 2 <= b]


def envelope(d):
    """RMS in dB every 10 ms (30 ms window) of the transcript's 16 kHz audio."""
    import numpy as np
    raw = subprocess.run([FF, "-v", "error", "-i", os.path.join(d, "audio16k.wav"), "-f", "f32le", "-ac", "1", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    hop, win = 160, 480
    n = max(1, (len(x) - win) // hop)
    sq = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    i0 = np.arange(n) * hop
    rms = np.sqrt((sq[i0 + win] - sq[i0]) / win)
    return 20 * np.log10(rms + 1e-9)


def level_at(env, t):
    i = int(round(t * 100)) - 1  # window centred on t
    return float(env[max(0, min(len(env) - 1, i))])


def quietest(env, t, edge, words, i, j):
    """Quietest point within 0.15 s of t that keeps the kept words whole."""
    lo, hi = t - 0.15, t + 0.15
    if edge == "in":
        hi = min(hi, words[i]["s"] + 0.03)
    else:
        lo = max(lo, words[j]["e"] - 0.03)
    best = None
    for k in range(int(lo * 100), int(hi * 100) + 1):
        v = level_at(env, k / 100)
        if best is None or v < best[1]:
            best = (k / 100, v)
    return best if best else (None, None)


def check(d, picks_path, write=False, snap=False):
    import numpy as np
    words = load_words(d)
    env = envelope(d)
    speech = float(np.percentile(env, 90))
    picks = json.load(open(picks_path))
    errors = 0
    seen = []
    for p in picks:
        msgs = []
        E = lambda m: msgs.append("ERROR " + m)
        W = lambda m: msgs.append("warn  " + m)
        rs = p["ranges"]
        idx_all, texts = [], []
        total = 0.0
        for k, (a, b) in enumerate(rs):
            if b <= a:
                E(f"range {k + 1} ends before it starts"); continue
            total += b - a
            idx = words_in(words, a, b)
            if not idx:
                E(f"range {k + 1} {a:.2f}-{b:.2f} holds no words"); continue
            i, j = idx[0], idx[-1]
            # The edge itself, measured on the audio (Whisper's word times butt words together, so they can't say
            # whether a cut lands in silence). Loud = within 18 dB of the take's speech level.
            for edge, t in (("in", a), ("out", b)):
                lvl = level_at(env, t)
                if lvl > speech - 18:
                    q, ql = quietest(env, t, edge, words, i, j)
                    note = f"quiet spot at {q:.2f} ({ql - speech:+.0f} dB)" if q is not None else "no quiet spot within 0.15 s: move the edge to another sentence"
                    W(f"range {k + 1} {edge} {t:.2f} lands on voice ({lvl - speech:+.0f} dB vs speech): {note}")
                    if snap and q is not None:
                        if edge == "in": rs[k][0] = a = round(q, 2)
                        else: rs[k][1] = b = round(q, 2)
            # a word clearly cut in half (more than Whisper's timing slop)
            if i > 0 and words[i - 1]["e"] > a + 0.15 and words[i - 1]["s"] < a - 0.05:
                W(f"range {k + 1} may start inside \"{words[i - 1]['w']}\" ({words[i - 1]['s']:.2f}-{words[i - 1]['e']:.2f})")
            if j + 1 < len(words) and words[j + 1]["s"] < b - 0.15 and words[j + 1]["e"] > b + 0.05:
                W(f"range {k + 1} may end inside \"{words[j + 1]['w']}\" ({words[j + 1]['s']:.2f}-{words[j + 1]['e']:.2f})")
            if not re.search(r"[.!?]$", words[j]["w"]) and k == len(rs) - 1:
                W(f"last range ends mid-sentence on \"{words[j]['w']}\"")
            if b - a < 1.2:
                W(f"range {k + 1} is {b - a:.2f} s: very short splices are hard to hide")
            idx_all += idx
            texts.append(" ".join(words[x]["w"] for x in idx))
        total = sum(b - a for a, b in rs)  # after any --snap moves
        if not idx_all:
            print(f"\n== {p['slug']}"); print("\n".join(msgs)); errors += 1; continue
        f0 = norm(words[idx_all[0]]["w"])
        f1 = norm(words[idx_all[1]]["w"]) if len(idx_all) > 1 else ""
        if f0 in BAD_FIRST or (f0, f1) in BAD_FIRST_2:
            E(f"opens on \"{words[idx_all[0]]['w']}\": start one word later, on the claim")
        if f0 in DANGLING:
            W(f"opens on \"{words[idx_all[0]]['w']}\": does it need earlier context?")
        first_sent = []
        for x in idx_all:
            first_sent.append(words[x]["w"])
            if re.search(r"[.!?]$", words[x]["w"]):
                break
        fs = " ".join(first_sent)
        if fs.endswith("?"):
            W(f"opens on a spoken question (worst opener): \"{fs}\". Start on the claim it implies")
        # the first 6 s of the finished clip, across joins
        op, acc = [], 0.0
        for a, b in rs:
            op += [words[x]["w"] for x in words_in(words, a, b) if acc + words[x]["s"] - a < 6]
            acc += b - a
        opening = " ".join(op).lower()
        for h in HEDGES:
            if h in opening:
                W(f"hedge in the first 6 s: \"{h}\". Cut the nuance, go in a straight line")
        lw = norm(words[idx_all[-1]]["w"])
        if lw in BAD_LAST:
            E(f"ends on \"{words[idx_all[-1]]['w']}\": end on the payoff line")
        if total < 30 or total > 90:
            E(f"{total:.1f} s: reels run 30-90 s")
        elif total < 35 or total > 60:
            W(f"{total:.1f} s: the sweet spot is 35-60 s")
        if len(rs) > 5:
            W(f"{len(rs)} ranges: heavy cutting inside a clip performs worst; trim the front, ship the rest whole")
        for s2, r2 in seen:
            for a, b in rs:
                for a2, b2 in r2:
                    if min(b, b2) - max(a, a2) > 2:
                        W(f"overlaps {s2} by {min(b, b2) - max(a, a2):.1f} s")
        seen.append((p["slug"], rs))
        joins, acc = [], 0.0
        for a, b in rs[:-1]:
            acc += b - a; joins.append(round(acc, 2))
        script = " | ".join(texts)
        if write:
            p["script"] = " ".join(texts); p["total_s"] = round(total, 2); p["joins"] = joins
        errors += sum(m.startswith("ERROR") for m in msgs)
        print(f"\n== {p['slug']}  {total:.1f} s  {len(rs)} range(s)  joins at {joins}  score {p.get('score', '?')}")
        print(f"   title: {p.get('title_idea', '')}")
        print("   " + script)
        for m in msgs:
            print("   " + m)
    if write:
        json.dump(picks, open(picks_path, "w"), indent=1)
    print(f"\n{len(picks)} picks, {errors} error(s)")
    return errors


# ---------------------------------------------------------------- build
def frame_rate(src):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", src],
                       capture_output=True, text=True, check=True).stdout
    return r.split()[0].strip(",")


def build_one(src, out, ranges, grade=False):
    fps = frame_rate(src)
    tmp = tempfile.mkdtemp(prefix="ksrc-")
    parts = []
    for i, (a, b) in enumerate(ranges):
        dur = b - a
        p = os.path.join(tmp, f"p{i}.mov")
        vf = ["-vf", GRADE] if grade else []
        subprocess.run([FF, "-v", "error", "-nostdin", "-y", "-threads", "4", "-ss", f"{a:.3f}", "-i", src, "-t", f"{dur:.3f}", "-filter_threads", "2", *vf,
                        "-af", f"afade=t=in:d=0.008,afade=t=out:st={max(dur - 0.008, 0):.3f}:d=0.008",
                        "-c:v", "prores_ks", "-threads", "6", "-profile:v", "2", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2",
                        "-r", fps, p], check=True)
        parts.append(p)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    # thread and lookahead limits: 4K x264 on every core holds 3.6-4 GB, this holds 1.5 GB and looks the same (SSIM 0.997)
    part = out + ".part.mp4"                           # a stopped build never leaves a broken source.mp4 behind
    subprocess.run([FF, "-v", "error", "-nostdin", "-y", "-threads", "2", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c:v", "libx264", "-threads", "6", "-x264-params", "rc-lookahead=20", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", fps,
                    "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", part], check=True)
    os.replace(part, out)
    subprocess.run(["rm", "-rf", tmp])


def build(video, picks_path, root, slugs, grade=False):
    for p in json.load(open(picks_path)):
        if slugs and p["slug"] not in slugs:
            continue
        d = os.path.join(root, p["slug"])
        os.makedirs(d, exist_ok=True)
        out = os.path.join(d, "source.mp4")
        build_one(video, out, p["ranges"], grade)
        joins, acc = [], 0.0
        for a, b in p["ranges"][:-1]:
            acc += b - a; joins.append(round(acc, 2))
        json.dump({**p, "src_video": os.path.abspath(video), "joins": joins, "graded": grade},
                  open(os.path.join(d, "pick.json"), "w"), indent=1)
        print(out, round(sum(b - a for a, b in p["ranges"]), 2), "s, joins", joins)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(1)
    cmd, rest = a[0], a[1:]
    if cmd in ("transcribe", "build"):
        from pathlib import Path as _P
        sys.path += [str(d / "engine") for d in _P(__file__).resolve().parents if (d / "engine" / "heavy.py").exists()][:1]
        from heavy import guard; guard()                  # one heavy job at a time (engine/heavy.py)
    if cmd == "transcribe":
        transcribe(rest[0], rest[1])
    elif cmd == "find":
        find(rest[0], rest[1], rest[2] if len(rest) > 2 else None)
    elif cmd == "check":
        sys.exit(1 if check(rest[0], rest[1], "--write" in rest or "--snap" in rest, "--snap" in rest) else 0)
    elif cmd == "build":
        g = "--grade" in rest
        rest = [x for x in rest if x != "--grade"]
        build(rest[0], rest[1], rest[2], rest[3:], g)
    else:
        print(__doc__); sys.exit(1)
