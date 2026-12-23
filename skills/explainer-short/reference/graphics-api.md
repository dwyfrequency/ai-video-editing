# Writing scenes (`graphics.js`)

Plain JavaScript inserted into `templates/overlay.tpl.html`. Times are seconds in the source. The canvas is 1080x1920.
Images load relative to `<project>/work/`, so write `../assets/<file>`.

| Call | What it draws |
|---|---|
| `T1(text, top, t0, t1)` | Bold title, centred, 84 px. Keep the clip's first title at `top` 225 or lower. |
| `SF(text, top, t0, t1, underlineAt)` | Serif italic line under a T1 (T1's top + 102). The underline draws in at `underlineAt`. |
| `LAB(text, top, t0, t1)` | Label box in the accent colour. Section names. |
| `CARD(left, top, width, icon, text, t0, t1)` | Dark card with an accent bar and an icon (`glass`, `pin`, `spark`). Stack 160 px apart. |
| `add(html, t0, t1, {enter, dur, fn})` | Anything else. `enter`: `'rise'` (default), `'fade'`, `'none'`. `fn(t, el)` runs every frame. |
| `eo(p)`, `eio(p)`, `clamp(x)` | Ease out, ease in-out, clamp to 0-1. Use as `eio((t - start) / duration)`. |

Positioned HTML goes in `<div class="a" style="left:..;top:..">`; `class="a c"` centres it. `var(--accent)` is the accent colour.
Fonts: `P` (Poppins 500/700), `PX` (Poppins ExtraBold Italic), `IS` (Instrument Serif Italic).

Animate only from `t`, never with CSS transitions or timers: frames are rendered out of order.

Scene ideas: a wall of recognisable images that narrows to the ones that prove the claim; two objects side by side, the second arriving
on its word; a real screenshot with the key line boxed; one metaphor drawn as a single SVG that changes on each beat; rows whose bars fill
on each spoken number.
