---
name: reel-storyboard
description: Plan a short video beat by beat before building it. Sets each script line beside three visual options with a pick and a reason, on one self-contained HTML page. Use after the cut is final and before any graphics, or when someone asks to "storyboard", "plan the visuals" or "show me options".
---

# Reel storyboard

Changing a storyboard costs one line of text. Changing a finished render costs a rebuild.

You need the cut's transcript with times (`word-cut` writes it) and the layouts in `templates/components.json`.

1. **Split into beats.** A new beat only where the picture should change: a topic, a list item, a number, a turn, the payoff.
   A 50 s clip usually has 5-9 beats. The speaker carries the rest.
2. **Three options per beat:** `house` (the plain look), `format` (the look chosen for this video) and `creative` (one new idea).
   Each names a layout, what is on screen, where text sits, how it enters and leaves, and where the speaker is.
3. **Make stills** where they help: a frame from the cut, a photo, a screenshot of a simple HTML mock-up.
4. **Pick** one per beat and put the reason in `intent`. At most one creative pick per video.
5. **Build the page:** `python3 <this skill>/scripts/storyboard_page.py storyboard.json storyboard.html`. The input format is at the
   top of the script. Show the page and wait for the user's choices.
6. **Learn.** Add each approved or rejected frame to `templates/bank.jsonl`, one JSON object per line:
   `{"template", "beat_type", "desc", "approved", "date", "note"}`. Check it first next time.

Rules: never add words the speaker didn't say. Every graphic must read with the sound off. Text appears on its word, not before.
One accent effect per video.
