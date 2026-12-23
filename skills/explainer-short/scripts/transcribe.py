"""transcribe.py <proj>: word-level transcript of the source -> <proj>/work/transcript.json
Mac (Apple Silicon): mlx-whisper large-v3-turbo. Elsewhere: faster-whisper. The model downloads once on first run."""
import sys, os, json, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_plan, FF
from pathlib import Path as _P
sys.path += [str(d / "engine") for d in _P(__file__).resolve().parents if (d / "engine" / "heavy.py").exists()][:1]
from heavy import guard; guard()                  # one heavy job at a time (engine/heavy.py)
LITERAL_PROMPT = "Umm, so, so I, I was like, uh, you know."      # keeps stutters and restarts, so captions match the audio
proj = os.path.abspath(sys.argv[1]); PL = load_plan(proj); W = os.path.join(proj, "work"); os.makedirs(W, exist_ok=True)
wav = os.path.join(W, "audio16k.wav")
subprocess.run([FF, "-v", "error", "-y", "-i", PL.SRC, "-vn", "-ac", "1", "-ar", "16000", wav], check=True)
try:
    import mlx_whisper
    r = mlx_whisper.transcribe(wav, path_or_hf_repo="mlx-community/whisper-large-v3-turbo", word_timestamps=True, language="en",
                               initial_prompt=LITERAL_PROMPT, condition_on_previous_text=False, verbose=None)
except ImportError:
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel("large-v3-turbo", device="auto", compute_type="int8").transcribe(
        wav, language="en", word_timestamps=True, initial_prompt=LITERAL_PROMPT, condition_on_previous_text=False)
    r = {"segments": [{"start": s.start, "end": s.end, "text": s.text,
                       "words": [{"word": w.word, "start": w.start, "end": w.end} for w in s.words or []]} for s in segs]}
json.dump(r, open(os.path.join(W, "transcript.json"), "w"), indent=1, default=float)
ws = [w for s in r["segments"] for w in s["words"]]
open(os.path.join(W, "transcript.txt"), "w").write("\n".join(f"{float(w['start']):7.2f}  {w['word'].strip()}" for w in ws))
print(len(ws), "words ->", os.path.join(W, "transcript.txt"), "(one word per line with its start time)")
