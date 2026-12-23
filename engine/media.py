"""Small shared helpers: run ffmpeg, read a video's size and length, find a spoken phrase in a transcript."""
import json, re, subprocess, sys


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"ffmpeg failed:\n{r.stderr[-3000:]}")
    return r


def probe(path):
    """Display size (phones store portrait video sideways with a rotation flag; ffmpeg auto-rotates on decode)."""
    out = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
               "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(path)]).stdout
    j = json.loads(out)
    st = j.get("streams", [{}])[0]
    rot = next((int(d["rotation"]) for d in st.get("side_data_list", []) if "rotation" in d), 0)
    w, h = (st.get("height"), st.get("width")) if abs(rot) % 180 == 90 else (st.get("width"), st.get("height"))
    return w, h, float(j["format"].get("duration", 0) or 0)


def norm(w):
    return re.sub(r"[^a-z0-9$%']", "", w.lower())


def find_phrase(placed, phrase, end=False):
    """Output time where a spoken phrase starts (or ends). 'a|b' allows alternatives."""
    toks = [norm(w["w"]) for w in placed]
    for alt in phrase.split("|"):
        want = [norm(x) for x in alt.split() if norm(x)]
        for i in range(len(toks) - len(want) + 1):
            if toks[i:i + len(want)] == want:
                return placed[i + len(want) - 1]["e"] if end else placed[i]["s"]
    sys.exit(f'cue phrase not said in the kept cut: "{phrase}"')


def when(v, placed, total, end=False):
    if v is None or v == "end":
        return total if end else 0.0
    if v == "start":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    return find_phrase(placed, v, end)
