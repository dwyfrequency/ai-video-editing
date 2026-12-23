---
name: talk-clip
description: Turn a wide stage, workshop, podcast, webinar or screen-share clip into a vertical reel. Two styles - talk (cropped to follow the speaker, boxed caps title, phrase captions, cards and second shots on the key lines) and band (the whole wide picture on black, title above, captions below). Use for "podcast clip", "stage clip", "talk clip", "workshop clip", "make this vertical", "letterbox clip" or "clip this call".
---

# Talk clip

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`. Renderer: `$REPO/engine/reel.py`.

| Style | Use it when | What it looks like |
|---|---|---|
| `talk` | You can see the speaker's face well: stage, workshop, podcast | Fills the frame and follows the face. Cards sit under the captions, or take the top half |
| `band` | The whole picture matters: a screen share, a wide two-shot, or many clips to make fast | The clip across the middle on black. Title above it all the way through, captions below |

## Rules that decide whether it looks good

- **The line does the work.** Pick 20-50 s that open on the strongest sentence and end on a finished thought. `clip-picker` finds them, `word-cut` tightens them.
- **The title opens a question the clip answers.** Two short lines. In `talk` it leaves after the hook. In `band` it stays, with a smaller (line in brackets) saying who is speaking or why to listen.
- **In `talk`, change something every 3-6 s once the hook is over**: a card, a second shot, or back to the full frame. Leave the speaker alone on emotional lines.
- **Cards say only what was said**, and build on the words. A framework is a `doc` or `list`, a comparison is `compare`, a story about messages is `chat`.
- **Split screen** (`split`) is for the person who asked the question, a real screenshot, or a card that needs room.
- **Screen shares:** check for names, emails, numbers and tabs that shouldn't be public, and `crop` them out or ask. Get the OK of anyone else on screen.

## Steps

1. `$PY $REPO/engine/transcribe.py clip.mp4 --out work`. Read it. Put misheard words in `fixes`.
2. Tell the user the title, the beats and the ending you plan. Then write `plan.json` (complete ones in `examples/`).
3. `$PY $REPO/engine/reel.py plan.json --stills`. Fix every warning. Is the right person in frame? Is the title off the mouth?
4. `$PY $REPO/engine/reel.py plan.json`. Look at the check sheet in `work/`, one frame a second, then run `video-review`.

Two people in one wide shot: the crop follows the biggest face. Set `speaker_x` (0-1 across the frame) to follow the other one. It follows one person; to show both, use `band`.

## The plan

```json
{"style": "talk", "source": "clip.mp4", "words": "work/clip.words.json", "out": "reel.mp4", "accent": "#C81E1E",
 "title": ["Why clients leave", "in month two"], "title_until": "so what we do", "bold": ["onboarding", "refund"],
 "scenes": [
   {"at": 0, "type": "speaker"},
   {"at": "so what we do", "type": "split", "kind": "doc", "title": "Onboarding", "head": "First 7 days",
    "items": [{"text": "Kick-off call", "at": "kick off", "mark": true}, {"text": "First quick win", "at": "quick win"}]},
   {"at": "that is it", "type": "speaker"},
   {"at": "comment", "type": "cta", "keyword": "ONBOARD"}]}
```

`at` is a spoken phrase or seconds. Paths are relative to the plan.

| Scene | Styles | Keys |
|---|---|---|
| `speaker` | both | none |
| `card` | talk | a card under the captions, picture darkened behind it. Up to 4 lines |
| `split` | talk | top half: `pic` (a still or a silent video) or a card. Bottom half: the speaker |
| `cta` | both | `keyword`, and `for` (what they get). In `band` it replaces the title |

Card kinds and picture options are the same as in `$REPO/skills/green-screen/SKILL.md`.

**Whole reel:** `bold` (words to stress in captions, talk only), `fixes`, `"captions": false`, `"captions": "over"` (band only: on the picture, for faces; the default is under it, for screens), `zoom` (1.1 = tighter, talk only), `speaker_x`, `crop` ([left, top, right, bottom], 0-1, band only).
