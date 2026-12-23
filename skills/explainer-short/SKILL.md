---
name: explainer-short
description: Turn one seated talking-head take into a finished 9:16 explainer short. A dark dot-grid board with animated scenes, the speaker in a rounded window with the head breaking out above it, hard cuts to close-ups with eased zooms, one-word captions and two-font titles. Outputs a ProRes master and an upload-ready MP4. Use when someone says "explainer edit", "make this an explainer short" or "animate what I'm saying".
---

# Explainer short

The look is fixed by `config.json` and `templates/`. Your job is the creative part: where cuts and close-ups go, and the scene for each idea.

Read `reference/style-rules.md` and `reference/graphics-api.md` first. `examples/to-do-lists/` is a small worked project.

`SK` = this skill's real folder (follow the link). Commands use `$SK/.venv/bin/python`.

## 0. Setup, once per machine
If `$SK/.venv` or `$SK/node_modules` is missing, run `bash $SK/setup.sh`. Needs Python 3.11 (or `uv`), Node 18+, `curl` and `unzip`.

One heavy job at a time: the scripts queue themselves through `engine/heavy.py`. Never start renders with `&`. Exit code 75 means the job was
stopped for memory: close some apps and run it again.

## 1. New project
```bash
$SK/.venv/bin/python $SK/scripts/new_project.py "<video>" "<project>"
```
Writes `plan.py`, an empty `graphics.js`, `assets/` and `work/`. The input should be one seated speaker, landscape, framed from the chest up with space around them, face clearly visible.
Say so before going on if it isn't.

## 2. Transcribe and track the face
```bash
$SK/.venv/bin/python $SK/scripts/transcribe.py "<project>"
$SK/.venv/bin/python $SK/scripts/face.py "<project>"
```
Read `work/transcript.txt` all the way through. Correct misheard words with `WORD_FIXES`, and ask when unsure. `CENSOR` changes
swear words on screen only.

## 3. Plan the edit (`plan.py`)
- **SEGS** covers the whole clip, alternating `"B"` (board) and `"C"` (close-up). Close-ups go on punchlines and questions, 1.5-3 s
  each, 25-40% of the runtime. Cut between words. The picture changes at least every 3-4 s.
- **PHRASES**: one or two key lines, shown in serif on a close-up instead of single words.
- **ZOOMS**: each close-up holds, then pushes about 15% over 0.6-1.0 s on the key word. Some open at 1.12 and ease back.

## 4. Write the scenes (`graphics.js`)
One scene per board segment, showing what is being said, timed to the words. The first scene matters most: use something the audience
recognises in the first second. Use real screenshots for proof (in `assets/`), and never invent results, numbers or quotes.

## 5. Check stills, then render
```bash
bash $SK/scripts/test.sh "<project>" check <frame> <frame> ...   # frame = seconds x fps
bash $SK/scripts/render.sh "<project>" <slug>
```
On the test sheet: nothing overlaps, runs off the frame, sits under the caption or crosses the face. Fix and test again before rendering.

Outputs: `out/<slug>.mov` (master), `out/<slug>.mp4` (upload copy), `work/sheets/qa.jpg` (two frames a second). Look at the QA sheet, then
give the user the MP4 and the choices they may want changed: the hook, the close-ups, any word you corrected.

For changes, edit `plan.py` or `graphics.js`, test those frames, and render again. Never modify the source or re-time the audio.
