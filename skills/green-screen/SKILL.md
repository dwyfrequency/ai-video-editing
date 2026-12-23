---
name: green-screen
description: Turn one talking clip into a vertical green-screen reel, no real green screen needed. The speaker is cut out at the bottom of the frame while the background changes on the words - a 2x2 of pictures at the open, phone Notes pages, white cards, live handwritten drawings, full pictures and a comment-keyword page. Use for "2x2", "green screen reel", "Notes reel", "Notes app style" or "cut me out over pictures".
---

# Green screen

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`. Renderer: `$REPO/engine/reel.py`.

Best input: one person, chest up, facing the camera, head and shoulders inside the frame. Phone selfies work well. Start from a finished cut (`word-cut` first).

## The shape of the reel

| Part | What it is |
|---|---|
| Opening, 3-5 s | One still 2x2 with the title on white pills across the middle, there from the first frame |
| Beats, 1.5-4.5 s each | Hard cuts on the word. Mix Notes pages, cards, drawings and full pictures. Nothing zooms |
| Speaker | Cut out, bottom centre, in every scene. One or two full-frame `speaker` beats give the eye a rest |
| Captions | One word at a time, just above the hair. Automatic |
| Ending, 3-5 s | A cream page: headline, a cover, Comment "KEYWORD" |

For a pure **Notes reel**, skip the 2x2 and make every scene `notes`.

## Rules that decide whether it looks good

- **Every picture shows the exact words under it.** If you have to explain the link, swap it. A new idea gets a new picture.
- **The 2x2 stops the scroll.** Pick people, scenes or objects the audience knows at a glance and can link to the title in five words. Never four
  similar pictures. Put faces in the outer half of the two lower tiles, because the speaker's head covers the middle.
- **Notes headlines are two short lines**, about 2-3 words each: the set-up, then the turn. Not a copy of the caption.
- **Draw it when the point is a process, a comparison or a feeling.** Two to four drawings a reel. Let each finish before the scene ends.
- **Cards say only what was said.** Never invent a number, result or quote. Proof is a real screenshot the user gave you.
- **Pictures:** use the user's own, or ones they have the right to use. Ask when unsure. Credit a source when its licence says so. Never put a real
  person next to a claim they didn't make, or anything that suggests they endorse the speaker.

## Steps

1. `$PY $REPO/engine/transcribe.py cut.mp4 --out work`, then read the whole transcript. Put misheard words in `fixes`.
2. List the beats with the picture for each one, and show the list to the user before building. This is where a weak reel gets fixed.
3. Collect the pictures in `pics/`. Look at every one at full size. The longest side should be 1200 px or more.
4. Write `plan.json` (below; a complete one is in `examples/plan.json`).
5. `$PY $REPO/engine/reel.py plan.json --stills`. Fix every warning and look at the sheet: faces covered? words cut off? cut-out clean around hair and hands?
6. `$PY $REPO/engine/reel.py plan.json`. Then look at the check sheet in `work/`, one frame a second, and at the moments with the widest hand movements.
7. Run `video-review` on the MP4 before you hand it over.

If the cut-out breaks up on a beat (fast hands, a chair or lamp behind the head), set `"speaker": false` on that scene or make it a `speaker` scene.

## The plan

```json
{"style": "green", "source": "cut.mp4", "words": "work/cut.words.json", "out": "reel.mp4", "accent": "#1F5EFF",
 "title": ["Why you should hire", "before you're ready", "(the empty desk rule)"],
 "scenes": [
   {"at": 0, "type": "grid", "pics": ["pics/a.jpg", "pics/b.jpg", "pics/c.jpg", {"src": "pics/d.jpg", "x": 0.8}]},
   {"at": "most people wait", "type": "notes", "head": ["Waiting for", "the right time"], "pic": "pics/wait.jpg"},
   {"at": "comment hire", "type": "cta", "head": ["Know who to hire", "and when"], "cover": ["Hiring", "Checklist"], "keyword": "HIRE"}]}
```

`at` is a spoken phrase (the scene starts on its first word) or seconds. Phrases are searched from the scene before, so repeats are fine. Paths are relative to the plan.

| Scene | Keys |
|---|---|
| `grid` | `pics`: exactly four, top left, top right, bottom left, bottom right |
| `notes` | `head`: two lines. Then `pic` or `draw` |
| `card` | `kind` and its keys below, `title` (small, in the window bar), `head` |
| `picture` | `pic`. `"whole": true` shows all of it over a blurred copy, for wide pictures |
| `speaker` | the real footage, full frame |
| `cta` | `head`, `keyword`, and `cover` (two lines) or `pic` |

Any picture can be `{"src", "x", "y", "crop": [left, top, right, bottom], "from": seconds}`: `x` and `y` (0-1) say what to keep in view, `from` is for video. Short
silent videos work anywhere except in `grid` and `notes`, where they show as a still.

**Cards.** `items` are plain strings or `{"text", "at", ...}`. `at` makes one appear on its word.

| `kind` | Items |
|---|---|
| `list` | up to 6, `"mark": "no"` for a red cross |
| `compare` | two, each with `lines` and `mark` |
| `bars` | `value`, `text`, optional `label`. The last bar gets the accent colour, or set `"accent": true` |
| `chat` | messages, `"me": true` for the right side |
| `doc` | lines of a page, `"mark": true` highlights one |
| `number` | no items: `big`, `sub`, optional `big_at` |

**Drawings** (`draw` on a `notes` scene) use the item types in `$REPO/skills/marker-draw/SKILL.md`. Positions are 0-1 of the whole frame. Keep them between y 0.28 and 0.57
and x 0.08 and 0.92. Default colour is black.

**Whole reel:** `title_until` (phrase or seconds; default is the end of the first scene), `fixes` ({"heard": "meant"}), `"captions": false`, `clock` (time on the Notes page),
`speaker_size` (1 = normal), `speaker_at` (0-1 across, default 0.5).
