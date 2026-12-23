#!/usr/bin/env python3
"""Draw a storyboard (or a day's review queue) as one self-contained HTML page.

Usage: python storyboard_page.py storyboard.json OUT.html

storyboard.json:
{"title": "Why to-do lists fail", "recipe": {"format": "full-frame", "look": "clean"},
 "beats": [{"t": "0.0-2.8", "line": "You finish the day with more tasks than you started...",
            "intent": "name the pain", "pick": 0,
            "variants": [{"kind": "house", "desc": "Speaker only, hook line above the head", "still": "frames/b1_v1.jpg", "template": "hook-line"},
                         {"kind": "recipe", "desc": "...", "still": null},
                         {"kind": "creative", "desc": "...", "still": null}]}]}

Stills are embedded so the page can be sent or published as is. The page shows each line beside its three variants,
the picked one outlined, and the reason text.
"""
import base64, html, json, mimetypes, os, sys


def embed(path, base):
    if not path:
        return None
    p = path if os.path.isabs(path) else os.path.join(base, path)
    if not os.path.exists(p):
        return None
    mime = mimetypes.guess_type(p)[0] or "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(open(p, "rb").read()).decode()


def main(src, out):
    sb = json.load(open(src))
    base = os.path.dirname(os.path.abspath(src))
    e = html.escape
    rows = []
    for i, b in enumerate(sb.get("beats", [])):
        cells = []
        for j, v in enumerate(b.get("variants", [])):
            img = embed(v.get("still"), base)
            pic = f'<img src="{img}" alt="">' if img else '<div class="ph">no still yet</div>'
            picked = " picked" if b.get("pick") == j else ""
            cells.append(f'<div class="v{picked}"><div class="kind">{e(v.get("kind", ""))}'
                         f'{" · " + e(v["template"]) if v.get("template") else ""}</div>{pic}<p>{e(v.get("desc", ""))}</p></div>')
        rows.append(f'<section><div class="line"><div class="t">{e(str(b.get("t", "")))}</div><h3>{e(b.get("line", ""))}</h3>'
                    f'<div class="intent">{e(b.get("intent", ""))}</div></div><div class="vs">{"".join(cells)}</div></section>')
    rec = sb.get("recipe") or {}
    chips = "".join(f'<span><b>{e(k)}</b> {e(str(rec[k]))}</span>' for k in
                    ["format", "structure", "hook_style", "opening", "broll_mode", "caption_style", "accent", "look", "music_mood"] if k in rec)
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(sb.get('title', 'Storyboard'))}</title><style>
body{{margin:0;font:15px/1.45 -apple-system,Helvetica,Arial,sans-serif;background:#f6f5f2;color:#121014}}
header{{padding:24px 28px;background:#121014;color:#fff}} h1{{margin:0 0 10px;font-size:22px}}
.chips span{{display:inline-block;margin:0 8px 6px 0;padding:3px 10px;border-radius:12px;background:#2a2730;font-size:13px}}
.chips b{{color:#a99bff;font-weight:600;margin-right:4px}}
section{{display:grid;grid-template-columns:minmax(220px,1fr) 3fr;gap:18px;padding:18px 28px;border-bottom:1px solid #e3e0da}}
.t{{font:12px ui-monospace,monospace;color:#6b6670}} h3{{margin:4px 0;font-size:16px}} .intent{{color:#4d4852;font-size:13px}}
.vs{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
.v{{background:#fff;border:2px solid #e3e0da;border-radius:10px;padding:8px}} .v.picked{{border-color:#5e4af9}}
.v img,.ph{{width:100%;aspect-ratio:9/16;object-fit:cover;border-radius:6px;background:#ebe7df;display:flex;align-items:center;justify-content:center;color:#8a8590;font-size:12px}}
.kind{{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:#5e4af9;margin-bottom:6px}}
.v p{{margin:6px 0 0;font-size:13px}}
@media (max-width:800px){{section{{grid-template-columns:1fr}} .vs{{grid-template-columns:repeat(3,minmax(90px,1fr))}}}}
</style></head><body><header><h1>{e(sb.get('title', 'Storyboard'))}</h1><div class="chips">{chips}</div></header>
{''.join(rows)}</body></html>"""
    open(out, "w").write(page)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
