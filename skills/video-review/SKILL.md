---
name: video-review
description: First-pass review of a finished vertical video before a person sees it. Builds an evidence pack (frames with the spoken words under them, feed crops, pacing, loudness, on-screen text, title timing, numbers, typos), checks every frame against rules.md, and returns PASS, FIX or BLOCK with a timestamp and exact fix for each problem. Use after a render, or when someone says "review this", "QC this" or "check this edit".
---

# Video review

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`.

Watch the video, don't only measure it. The numbers say where to look; they are not the verdict. Say which checks you couldn't run.
Never change, move or delete the video. Write only into the review folder.

## 1. Read `rules.md` in full

## 2. Build the evidence

```bash
$PY $REPO/engine/review.py <video> [--profile default] [--words words.json] [--no-split]
```

It writes `review-<name>/`: `sheets/`, `crops.jpg`, `start.jpg`, `end.jpg`, `words.txt`, `ocr.json` and `report.json` with sorted
`auto_flags`. If there is a reference video, run it on that too and compare.

## 3. Look at everything

Open every sheet in order, then `crops.jpg`, `start.jpg` and `end.jpg`. Red lines are the side and top margins, orange is where the
app's caption area can start, cyan is the bottom interface line, dashed cyan is the button column.
On every tile ask: does this picture show what is being said under it?

To judge detail, pull the exact frame: `ffmpeg -ss <t> -i <video> -frames:v 1 -q:v 2 frame.jpg`.

## 4. How far to trust each flag

| Flag | Trust | Common false alarm |
|---|---|---|
| size, frame rate, loudness, true peak, channel balance | exact | none |
| black or frozen frames | high | a deliberate freeze or still graphic |
| cuts and holds | good | slow zooms and small picture swaps are missed |
| text outside the margins, text on the face | good | text inside the footage (phones, signs) |
| title | good | a title that is an image, or animates in word by word |
| music under the voice | good with Demucs, rough without | sound effects count as music |
| numbers on screen against speech | medium | a deliberate "from X to Y" |
| typos | medium | brand names and slang |
| tilt and colour | medium | wide lenses, coloured stage light |

Confirm each flag in the frames. Drop false alarms and say you dropped them.

## 5. Verdict

- **BLOCK:** can't be posted. Broken picture or sound, a clipped word, black frames at the end, invented proof, private details on
  screen, a wrong call to action, someone else's music or footage without rights.
- **FIX:** a reviewer would send it back.
- **NOTE:** would make it better.

Save `review-<name>/review.md` and return it:

```
## <file>: FIX (3 notes), 0:47, -15.8 LUFS
Hook: would the first 3 s stop the right viewer? One line.

1. FIX 0:00       Title runs past the right margin. Shrink it inside the line. [TEXT-1]
2. FIX 0:06-0:14  8 s on one wide shot. Punch in or cut away every 3 s. [PACE-1]
3. NOTE 0:21      Music is loud under "seven figures". Duck it 6 dB. [SOUND-2]

Checked and fine: ...
Dropped flags: ...
Couldn't check: ...
```

Most severe first. One line each: when, what is wrong, the exact fix, the rule. No rule, no note; a strong hunch goes under "Suggestions".

When the user gives a note the review missed, add it to `rules.md` as one checkable sentence.
