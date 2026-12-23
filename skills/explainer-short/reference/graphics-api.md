# Writing scenes (`graphics.js`)

The two looks have different building blocks. **Light** is second on this page.

## Dark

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

## Light

One `scene()` per board segment. Give it the segment's start and end, the HTML, and a function that moves things.

```js
scene(5, 9, WIN('w', 90, 330, 900, 540, 'Today', TEXT(40, 100, 44, 'Three things')), (t, $, $$) => {
  enter($('#w'), t, 5);
}, { title: ['Line one', 'line two'], sub: '(small line)' });   // the title is optional; use it on the first scene
```

`$('#id')` finds one element, `$$('.class')` finds all. The camera drift, the exit and the motion blur are automatic.
Use ids that are different in every scene.

| Building block | What it is |
|---|---|
| `WIN(id, x, y, w, h, name, html)` | White app window with a title bar. Inside it, y starts at the top of the bar (58 px tall). |
| `CARD(id, x, y, w, h, html)` | Plain white card. |
| `TEXT(x, y, size, text, css)`, `MID(y, size, text, css)` | Text at a point, or centred in its box. |
| `TAG(id, x, y, text)` | Accent label, for `slam()`. |
| `PIC(id, x, y, size, '../assets/file.png')` | Round picture. Use images you have the right to use. |
| `PERSON(id, x, y, size)` | Grey stand-in person, when there is no photo. |
| `TICK(id, x, y)`, `CROSS(id, x, y, w, h)` | Tick circle and cross-out, drawn by `tick()` and `cross()`. |

| Movement | What it does |
|---|---|
| `enter(el, t, at)` | A window or card tilts up into place. |
| `rise(el, t, at, distance)` | A row or small item slides up. |
| `slam(el, t, at, angle)` | A tag lands hard on its word. |
| `bump(el, t, at)` | A small pulse on something already there. |
| `draw(path, t, at, duration)` | An SVG line draws itself. |
| `tick(el, t, at)`, `cross(el, t, at)` | Draws a `TICK` or a `CROSS`. |
| `count(t, at, duration, from, to)` | A number counting up. Put it in `textContent`. |

Space: with a two-line title, graphics go from y 600 to 940; without one, from y 320 to 900. x 90 to 990. The caption is at about y 1010
and the speaker's hair starts at about y 1085.
