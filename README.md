# AI video editing skills for Claude Code

Seven skills that let Claude Code cut, plan, build and review talking-head videos on your own Mac.
You talk to Claude in plain words ("cut the mistakes out of this take") and it runs the scripts here.
Transcription, cutting, rendering and review all run locally.

| Skill | What it does | Say something like |
|---|---|---|
| `clip-picker` | Finds the short clips inside a long recording and cuts each one out | "find the reels in this webinar" |
| `word-cut` | Removes false starts, repeated takes, fillers and dead air | "cut the mistakes out of this take" |
| `watch-reference` | Breaks down how a reference video is edited: cuts, frames, transcript | "study how this reel is edited" |
| `reel-storyboard` | Plans the visuals beat by beat on one page before anything is built | "storyboard this clip" |
| `explainer-short` | Builds a 9:16 explainer: animated board, speaker cut-out, close-up zooms, captions | "make this an explainer short" |
| `marker-draw` | Draws handwritten notes and doodles over a finished video, in time with the words | "draw this while I talk" |
| `video-review` | Watches a finished video against a checklist, returns timestamped fixes | "review this edit" |

A normal run goes in that order, but each skill works alone.

## What you need

- A Mac with Apple Silicon (M1 or later), 16 GB of memory or more
- [Claude Code](https://claude.com/claude-code)
- [Homebrew](https://brew.sh), then: `brew install ffmpeg python@3.11 node yt-dlp`
- Apple's command line tools: `xcode-select --install`
- About 5 GB of free disk space

## Install

```bash
git clone https://github.com/dwyfrequency/ai-video-editing.git ~/ai-video-editing
~/ai-video-editing/install.sh
bash ~/ai-video-editing/skills/explainer-short/setup.sh   # only for explainer-short
```

Restart Claude Code. The installer links the skills into `~/.claude/skills` and skips any name you already use.
To update: `git -C ~/ai-video-editing pull`. To remove a skill, delete its link in `~/.claude/skills`.

## Your first edit

1. Put a talking-head take in a folder and open Claude Code there.
2. Say: "cut the mistakes out of take.mp4 and show me what you removed".
3. Watch the small preview it writes, then ask for changes in plain words.
4. Say: "make this an explainer short", or "draw the key points while I talk".
5. Say: "review the finished video".

Your original files are never changed. Every skill writes new files beside them.

## Make it yours

- **Colours of the explainer:** `accent` and `canvas` in `skills/explainer-short/config.json`.
- **Review rules:** `skills/video-review/rules.md`. Add a line each time you give the same note twice.
- **Review limits** (title length, loudness, margins): copy `engine/review_profiles/default.json` and name the copy after the account.
- **Storyboard layouts:** `skills/reel-storyboard/templates/components.json`.

## How it is laid out

```
engine/     shared scripts: transcribe, marker (drawing), review, heavy (memory guard)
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
