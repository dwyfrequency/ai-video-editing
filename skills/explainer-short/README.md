# explainer-short

Turns a seated talking-head video into a 9:16 explainer with animated scenes.

```bash
bash setup.sh   # once: Python packages, a headless Chrome, about 1 GB
```

Then tell Claude: "make this an explainer short: /path/to/video.mp4". Change the brand colours in `config.json`: `accent` for
boxes and underlines, `canvas.base` and `canvas.glow` for the background.
