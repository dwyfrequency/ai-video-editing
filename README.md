# AI video editing skills for Claude Code

Nine skills that let Claude Code cut, plan, build and review talking-head videos on your own Mac.
You talk to Claude in plain words ("cut the mistakes out of this take") and it runs the scripts here.
Transcription, cutting, rendering and review all run locally.

| Skill | What it does | Say something like |
|---|---|---|
| `clip-picker` | Finds the short clips inside a long recording and cuts each one out | "find the reels in this webinar" |
| `word-cut` | Removes false starts, repeated takes, fillers and dead air | "cut the mistakes out of this take" |
| `watch-reference` | Breaks down how a reference video is edited: cuts, frames, transcript | "study how this reel is edited" |
| `reel-storyboard` | Plans the visuals beat by beat on one page before anything is built | "storyboard this clip" |
| `green-screen` | Cuts the speaker out and changes the background on the words: a 2x2 of pictures, Notes pages, white cards, live drawings, a comment page. No real green screen needed | "make this a 2x2 green screen reel" |
| `talk-clip` | Turns a wide stage, podcast or screen-share clip vertical: follows the speaker with cards on the key lines, or keeps the whole picture on black with a title | "make this podcast clip vertical" |
| `explainer-short` | Builds a 9:16 explainer: animated board, speaker cut-out, close-up zooms, captions. Two looks, light and dark | "make this an explainer short, light board" |
| `marker-draw` | Draws handwritten notes and doodles over a finished video, in time with the words | "draw this while I talk" |
| `video-review` | Watches a finished video against a checklist, returns timestamped fixes | "review this edit" |

A normal run goes in that order, but each skill works alone.

**See it in use:** [EXAMPLES.md](EXAMPLES.md) has real Reels made in these styles, and what to copy from each.

## What you need

- A Mac with Apple Silicon (M1 or later), 16 GB of memory or more, and about 8 GB of free disk space
- [Claude Code](https://claude.com/claude-code), installed and signed in

## Install

Open the Terminal app and paste these one at a time. Wait for each to finish before the next.

1. Apple's command line tools. A window opens: click Install. If it says they are already installed, carry on.

   ```bash
   xcode-select --install
   ```

2. [Homebrew](https://brew.sh), if you don't have it. Follow the instructions on that page, including the "Next steps" it prints at the end.

3. The programs the skills use:

   ```bash
   brew install ffmpeg python@3.11 node yt-dlp
   ```

4. Download this repo and install the skills. This also downloads a speech model of about 1.6 GB, so it can take a while.

   ```bash
   git clone https://github.com/dwyfrequency/ai-video-editing.git ~/ai-video-editing
   ```

   ```bash
   ~/ai-video-editing/install.sh
   ```

5. Only if you want the animated explainer shorts:

   ```bash
   bash ~/ai-video-editing/skills/explainer-short/setup.sh
   ```

**Check it worked:** step 4 ends with a list of `linked:` lines and "Done". Step 5 ends with "explainer-short ready".
Then quit Claude Code, open it again and type `/skills`. The nine names from the table above should be listed.

The installer links the skills into `~/.claude/skills`. It skips any name you already use and tells you.

## Your first edit

Start with a short take, one or two minutes, of one person talking to the camera.

1. Put the video in its own folder, for example `~/Movies/first-edit/take.mp4`.
2. Open Claude Code in that folder. In Terminal:

   ```bash
   cd ~/Movies/first-edit && claude
   ```

3. Type: **"Cut the mistakes out of take.mp4 and show me what you removed."**
   Claude transcribes it, writes a small preview and lists every line it cut. Watch the preview, then say what to change:
   "keep the second line", "tighten the pause at 0:20". When you are happy, say "render the full-quality version".
4. Add visuals to the finished cut. Pick one:
   - **"Draw the key points on it while I talk."** Works on wide or vertical video.
   - **"Make this a 2x2 green screen reel."** Best for phone selfies. Have some pictures ready, or let Claude list what it needs.
   - **"Make this podcast clip vertical, with cards."** For wide stage, podcast and screen-share clips.
   - **"Make this an explainer short, light board."** Or "dark board". You get a vertical video. A wide (landscape) take framed from
     the chest up works best. The light board also takes a vertical phone clip.
5. Type: **"Review the finished video."** You get a list of fixes with timestamps. Say "fix 1 and 3" to act on them.

Claude asks before it runs commands, unless you have changed that setting. Your original video is never changed: new files are written
beside it, and Claude tells you where.

Got a long recording instead? Start with "find the best short clips in webinar.mp4". Want to copy a style? Say "study how this video is
edited" and paste a public link.

## If something goes wrong

| What you see | What to do |
|---|---|
| `brew: command not found` | Finish step 2, including the "Next steps", then open a new Terminal window |
| `Install ffmpeg first` or `Needs Python 3.10+` | Run step 3, then `install.sh` again. It is safe to re-run |
| Claude doesn't seem to know the skills | Quit and reopen Claude Code, then check `/skills`. You can also name one: "use word-cut on take.mp4" |
| `SKIP <name>: you already have a skill` | You already have a skill with that name. Rename yours, then run `install.sh` again |
| `waiting, another heavy job is running` | Normal. Jobs run one at a time, so let it queue |
| `STOPPED` or exit code 75 | The Mac was low on memory. Close other apps and ask Claude to run it again |
| `the cut-out tool isn't built` | Run `xcode-select --install`, then `install.sh` again |
| `no face found` | These styles need one person, face clearly visible, for the whole take |
| Anything else | Paste the error into Claude Code and ask it to fix the setup |

**Update:** `git -C ~/ai-video-editing pull`, then run `install.sh` again.
**Remove:** delete the nine links in `~/.claude/skills`, then the `~/ai-video-editing` folder.

## Make it yours

- **Colour of a green-screen reel or talk clip:** `accent` in its plan. Tell Claude your brand colour once.
- **Colours of the explainer:** `accent` and `canvas` in `skills/explainer-short/config.json`, once for each look. Pick an accent dark
  enough for white text on it.
- **Review rules:** `skills/video-review/rules.md`. Add a line each time you give the same note twice.
- **Review limits** (title length, loudness, margins): copy `engine/review_profiles/default.json` and name the copy after the account.
- **Storyboard layouts:** `skills/reel-storyboard/templates/components.json`.

## How it is laid out

```
engine/     shared scripts: transcribe, reel (green-screen and talk-clip), marker (drawing), review, heavy (memory guard)
skills/     one folder per skill: SKILL.md is what Claude reads, scripts/ is what it runs
install.sh  setup.sh  requirements.txt
```

`engine/heavy.py` runs one render or transcription at a time and stops a job that would run the machine out of memory.
If you see "waiting, another heavy job is running", leave it: it is queued. See what holds the queue with
`python3 engine/heavy.py status`.

## Good to know

- Speech is transcribed as English. Change `language="en"` in the transcribe scripts for another language.
- `watch-reference` only opens public links and never uses a login. Study other people's edits; don't reuse their footage, music or words.
- Splitting music from voice in a review is optional. Install [Demucs](https://github.com/adefossez/demucs) in
  `~/.cache/voice-iso/dm` and it is used automatically. Without it, music level is estimated from the gaps between words.
- No music, sound effects, memes or stock footage are included. Bring your own.

Third-party fonts and models are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
