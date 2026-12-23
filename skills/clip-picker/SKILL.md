---
name: clip-picker
description: Find the 30-90 second clips inside a long recording (webinar, podcast, training, livestream) and cut each one into its own source file. Transcribes with word times, scores picks on hook, clarity and payoff, checks every edge on the real audio, and writes picks.json. Use when someone says "find the reels in this", "clip this webinar", "mine this recording" or hands over a long video before any short is edited.
---

# Clip picker

One long recording in, a ranked `picks.json` and one `source.mp4` per pick out.

`REPO` = two folders up from this file's real path (follow the link). `PY=$REPO/.venv/bin/python`, `M=<this skill>/scripts/mine.py`.

Use the best quality file available, and only recordings the user owns or has permission to use.

## 1. Transcribe

```bash
$PY $M transcribe <video> work/<take>
```

Writes `words.json`, `transcript.txt` and the audio the edge checks use.

## 2. Read and pick

Read the whole transcript. About one clip per 5-8 minutes of good material. Fewer strong picks beat many average ones.

**A pick is one problem and one answer that a cold viewer can follow and finish.** Ask what the viewer should do next, and prefer
picks that lead there.

- **Open** on the claim, the payoff, a striking number, or the viewer's situation. Not on a question, not on "and / so / but / okay",
  not on a "this" or "they" that needs earlier context. One setup line at most.
- **Body:** trim the front and keep the rest whole. Remove restated lines and filler; keep the example, the number and the proof.
  Never reword, and never join lines in a way that changes what the speaker meant.
- **End** on the payoff line or a complete strong sentence.
- **Length:** 35-60 s is the sweet spot, 30-90 s the limit.

Score out of 100: hook 25, makes sense cold 25, payoff 20, concrete example 15, tightness 15. Drop anything under 60.

Get exact times:

```bash
$PY $M find work/<take> "first words of the line" "last words of the line"
```

## 3. Write picks.json

```json
[{"slug": "hire-too-early", "title_idea": "Why the first hire failed", "hook": "the biggest mistake is hiring too early",
  "ranges": [[716.72, 748.18], [749.89, 762.27]], "score": 82, "why": "one problem, one answer", "note": ""}]
```

## 4. Check

```bash
$PY $M check work/<take> picks.json --snap
```

It prints each script as it will play (`|` marks a join). `--snap` moves edges that land on voice to the nearest quiet spot.
Fix every ERROR. Fix each warning or say why the pick stands. Then read every script as a cold viewer.

## 5. Build

```bash
$PY $M build <video> picks.json clips [slug ...] [--grade]
```

Each pick becomes `clips/<slug>/source.mp4` plus `pick.json` with the join times. `--grade` adds light contrast for flat footage.

Transcribe each built source on its own and read it against the script: word times in a long file can be off by 0.2-0.5 s, so a
scrap of a cut word can survive. Hide each join with a layout change, a punch-in or a cutaway.

Hand over one line per pick: slug, length, score, why. List what you dropped and the reason.
