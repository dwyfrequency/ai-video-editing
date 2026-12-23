# explainer-short

Turns a seated talking-head video into a 9:16 explainer with animated scenes.

```bash
bash setup.sh   # once: Python packages, a headless Chrome, about 1 GB
```

Then tell Claude: "make this an explainer short, light board: /path/to/video.mp4".

- **Light:** pale canvas, white app-style windows, the speaker in a floating card that grows into the close-up. Wide or vertical clips.
- **Dark:** dot-grid board, one-word captions, two-font titles. Wide clips.

It works out the layout from the speaker's face, so it isn't tied to one person or camera. Change the brand colours in `config.json`:
`accent` for boxes and highlights, `canvas` for the background.
