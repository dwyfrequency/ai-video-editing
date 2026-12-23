---
name: marker-draw
description: Draw handwritten marker notes over a finished talking-head video, 16:9 or 9:16. Two styles, "doodle" (stick people, objects, metaphors; the default) and "written" (handwritten key words). Words, graphs, arrows, lists and icons are drawn stroke by stroke as the speaker says the line. Use when someone asks for handwritten drawings, doodles, sketches, tablet-style notes, "writing on the screen" or "draw it while I talk".
---

# Marker draw

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`, `M="$PY $REPO/engine/marker.py"`.

- **The drawing is the argument.** One picture carries a section and grows with it. It does not decorate every sentence.
- **Drawn live, on the word.** A title or frame that is only referred back to can already be there: `"pre": true`.
- **White is the pen.** Yellow = the key point, red = wrong, green = good. Two accents per board at most.
- **Colour footage for stories, `"look": "bw"` for the big framework moments.**
- Lines and circles may cross the face. Words may not.

## Two styles

| | `doodle` (default) | `written` |
|---|---|---|
| Draws | stick people, objects, metaphors, graphs | key words, graphs, timelines, cross-outs |
| Words | labels only, 0-2 a board | 1-3 words per label, up to 4 labels |
| Suits | stories, feelings, before / after | lists, steps, rankings, names |
| Example | `examples/doodle.json` | `examples/written.json` |

Doodle: draw the noun instead of writing it (deadline = calendar). With the sound off, does the picture still say it?
Written: the speaker says the sentence, the pen writes the noun, then does something to it (circle, cross out, stack).

Turning a line into a picture: who or what = a person or object, how much = a chart, when = a timeline or clock, how = shapes and
arrows, why = this + that = result. Metaphors that read fast: mountain + flag (goal), stairs (levels), tangle to straight arrow
(confusion to clarity), bomb (risk). One idea per board.

## Steps

1. Start from a finished cut (`word-cut` first). HDR sources are refused: export Rec.709.
2. `$PY $REPO/engine/transcribe.py cut.mp4 --out work`
3. Find empty space: write the plan with `"boards": []`, run `$M plan.json --grid 3 30 60` and look at the stills. Words go beside the
   head (16:9) or on the chest (9:16). Speakers move, so check several times.
4. Read the whole transcript and choose the moments: lists, comparisons, a journey, cause and effect. Reels: 2-4 boards.
5. Write the plan, then `$M plan.json --preview`. Fix every warning and look at every still.
6. `$M plan.json` renders. The audio is copied untouched. Look at frames mid-stroke and at the end of each board.

## Plan

```json
{"source": "cut.mp4", "out": "cut-marker.mp4", "words": "work/cut.words.json", "boards": [
  {"at": "three things", "until": "that is it", "look": "bw", "dim": 0.06, "items": [
    {"type": "text", "text": "the plan", "x": 0.05, "y": 0.06, "size": 0.075, "color": "yellow", "underline": true},
    {"type": "arrow", "from": [0.62, 0.55], "to": [0.73, 0.58], "color": "red", "at": "the first one"}]}]}
```

Paths are relative to the plan. `at` and `until` are spoken phrases or seconds: `at` is where the phrase starts, `until` where it ends. A phrase matches the first time it is said, so make it
long enough to be unique. Boards can't overlap. An item with no `at` follows the one before it. `until` on an item removes it early.

`x`, `y`, `from`, `to`, `pts` and the `w`, `h` of boxes are 0-1 of the frame. `size`, `r`, `ry` are 0-1 of the short side.

| type | keys |
|---|---|
| `text` | `text` (`\n` for lines), `x` `y` = top of line 1, `size` (.04 small, .075 normal, .11 title), `align`, `underline` |
| `num` | `n`, centre `x` `y`, `size` (a circled number) |
| `circle` | centre `x` `y`, `r`, `ry` |
| `arrow` | `from`, `to`, `bend` (-.4 to .4) |
| `line` | `pts`, `smooth`, `arrow` |
| `journey` | `from`, `to`, `bumps` 0-1, `power` (a bumpy line) |
| `scribble` | `from`, `to`, `size`, `n` (crosses something out) |
| `box` `table` `bars` | `x` `y` `w` `h`; table `cols` `rows`; bars `values` (`y` = the floor) |
| `stick` | centre `x` `y`, `size` = height, `pose` stand cheer point shrug run push sit, `mood` happy sad flat shock angry dead none, `flip`, `label` |
| `person phone check x star heart bulb eye camera play smile sad paw page calendar clock hourglass ghost brain rocket mountain flag stairs bag bomb house gift target magnet lock laptop fire cloud sun tangle burst` | centre `x` `y`, `size`, `label` |
| `draw` | anything else: centre `x` `y`, `size`, `strokes` on a 0-1 square, `"~.1,.2 .5,.5 .9,.2"` (`~` = curve) |

Every item also takes `color` (white red yellow orange green blue black or #hex), `pen` (thickness, 1 = normal) and `dur` (seconds).
Letters, digits and simple punctuation only.

Bright backgrounds swallow white ink: use `"dim"` 0.06 with bw, up to 0.2 in colour. Keep drawings off the caption line. A bw or dim
board also greys captions that are already burned in. A reel needs a title from the first frame: burned in, or a `"pre": true` text item.

The two examples share one script, `examples/script.txt`. Read it out loud on camera to try them.
