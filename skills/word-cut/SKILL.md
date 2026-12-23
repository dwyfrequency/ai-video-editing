---
name: word-cut
description: Cut a raw talking-head recording by its words with a local Whisper transcript. Removes false starts, repeated takes (last take wins), off-script chatter, fillers and dead air without cutting into a word, and writes a light preview. Use for scripted reads, ads, reels or any take with retakes, or when someone says "cut the mistakes", "first cut" or "tighten this take".
---

# Word cut

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`.

```bash
$PY <this skill>/scripts/wordcut.py RAW.mp4 --out work/<name> --proxy --no-render [--script script.txt]
```

## What it does

1. Transcribes with word times (`words.json`).
2. Marks words for removal:
   - **restart**: the same three words said again within a dozen words. The first try goes.
   - **earlier take**: a sentence said again within two minutes. The last take wins.
   - **off script** (with `--script`): a take that matches no script line, such as "let me go again".
   - **filler**: um, uh, erm.
3. Keeps 0.25 s of air each side of the kept words. A pause is only cut when that saves 0.4 s or more, so the edit stays calm.
4. Writes `edl.json` (ranges kept), `transcript.txt` (what the cut says), `report.md` (everything removed, with times) and
   `cut_480p.mp4` (preview). Leave out `--no-render` for the full-quality `cut.mp4`.

## After it runs

- Read `report.md`. Every "earlier take" and "off script" line is a judgement: check it against `transcript.txt`. Repetition can be
  deliberate. To keep or drop something by hand, edit a copy of `words.json` and re-run with `--words`.
- Look at the frames around each jump before the full render.
- Transcribe the finished cut and read it once more: no clipped words, no leftovers.
- Tell the user what was removed and how long the cut is. Never touch the source file.
