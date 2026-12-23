---
name: explainer-short
description: Turn one seated talking-head take into a finished 9:16 explainer short. Two looks - light (pale canvas, white app-style windows tilting in 3D, the speaker in a floating card that grows into the close-up, short phrase captions) and dark (dot-grid board, one-word captions, two-font titles, hard cuts). In both, the head breaks out above the window. Outputs a ProRes master and an upload-ready MP4. Use when someone says "explainer edit", "make this an explainer short", "light board", "dark board" or "animate what I'm saying".
---

# Explainer short

There are two looks, `light` and `dark`. Ask which one if the user hasn't said; suggest light for phone selfies. Each look is fixed by
`config.json` (colours and layout) and `templates/`. Your job is the creative part: where cuts and close-ups go, and the scene for each idea.

Read `reference/style-rules.md` and `reference/graphics-api.md` first. `examples/to-do-lists-light/` and `examples/to-do-lists/` (dark) are small worked projects.

`SK` = this skill's real folder (follow the link). Commands use `$SK/.venv/bin/python`.

## 0. Setup, once per machine
If `$SK/.venv` or `$SK/node_modules` is missing, run `bash $SK/setup.sh`. Needs Python 3.11 (or `uv`), Node 18+, `curl` and `unzip`.

One heavy job at a time: the scripts queue themselves through `engine/heavy.py`. Never start renders with `&`. Exit code 75 means the job was
stopped for memory: close some apps and run it again.

## 1. New project
```bash
$SK/.venv/bin/python $SK/scripts/new_project.py "<video>" "<project>" light      # or dark
```
Writes `plan.py`, an empty `graphics.js`, `assets/` and `work/`. The best input is one seated speaker, landscape, framed from the chest up with space around them,
face clearly visible. The light look also takes vertical phone clips: the card gets narrower. Say so before going on if the clip doesn't fit.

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
- **PHRASES** (dark): one or two key lines, shown in serif on a close-up instead of single words.
- **ZOOMS**: each close-up holds, then pushes about 15% over 0.6-1.0 s on the key word. Some open at 1.12 and ease back.
- **MORPHS** (light): the segment starts where the card grows or shrinks. The other changes are hard cuts. Two in three is the default.
- **CAPTIONS** (light): the words as spoken, two to four per caption, `|` between captions, `*word*` in the accent colour on the one
  that matters. Leave it empty for automatic captions with no colour. It never changes the audio, and a line that doesn't match is reported.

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
