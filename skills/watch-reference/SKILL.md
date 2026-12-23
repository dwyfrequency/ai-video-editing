---
name: watch-reference
description: Study how a reference video is edited. Turns a public link or a file into timestamped contact sheets, a cut map and a transcript, then a written breakdown of hook, rhythm, text, layout, B-roll and sound. Use when someone sends a video to copy the style of, asks "how is this edited", or before building a format for the first time.
---

# Watch a reference

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`.

```bash
$PY <this skill>/scripts/watch.py <public link or file> --out refs/<name>
```

Writes `frames/` (a still at every cut and at least every 3 s), `sheets/` (those stills in order), `cuts.json`, `transcript.txt`
and `MANIFEST.md`. Links need `yt-dlp`. Never log in or use browser cookies to download. If a video needs a login, ask the user for the file.

Read `MANIFEST.md`, then look at every sheet in order.

## Write refs/<name>/BREAKDOWN.md

- **Hook:** the first line said, the on-screen text, what happens in the first second and by 3 s.
- **Rhythm:** cuts per 10 s, the longest hold, where cuts land (words, beats, topic changes).
- **Text:** position, size against the frame width, words per caption, case, colour, how key words are marked.
- **Layout:** how the speaker is framed, what sits behind or beside them, how it changes per section.
- **B-roll and graphics:** share of the runtime, literal or abstract, how each enters and leaves.
- **Sound:** music style and level, effects and what they sit on. Say so if you could not listen.
- **Ending:** how the loop closes, the call to action.
- **Use:** three patterns written as rules. Patterns only, never their words, footage, music or graphics.
- **Avoid:** anything that clashes with the user's own brand.

Study three videos before changing a house rule. One video is one data point.
