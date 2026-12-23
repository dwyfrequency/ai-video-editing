#!/usr/bin/env python3
"""Marker: handwritten drawings over a finished talking-head video, any size (16:9 YouTube or 9:16 reels).

Look: someone drawing on a tablet over their own camera: a thick round pen, all-caps handwriting written stroke
by stroke, drawings that stay up and build, and the take fading to soft black and white for the big framework moments.
No font and no API: letters are single-line strokes, so they are really written, never wiped on.

  marker.py plan.json --grid 3 20        stills with a 0-1 grid and the face box, for placing things
  marker.py plan.json --preview          one still per board, just before it clears (seconds, not minutes)
  marker.py plan.json                    the video; prints layout warnings first

plan.json  {"source": "cut.mp4", "out": "cut-marker.mp4", "words": "work/cut.words.json", "boards": [...]}
  board    {"at": cue, "until": cue, "look": "bw" | "color", "dim": 0..0.4, "items": [...]}
  cue      a spoken phrase in the words file ("first up pets", "a|b" for alternatives), or output seconds
  item     {"type": ..., "at": cue (default: right after the previous item), "pre": true (already drawn when the
           board opens), "until": cue (pops off, like undo), "color", "pen": 1.0 (thickness), "dur": seconds}
x / y are 0-1 of the frame. Sizes (size, r, w of shapes) are 0-1 of the frame's SHORT side, so they read the same in both
formats. Types: see SHAPES below and skills/marker-draw/SKILL.md."""
import argparse
import json
import math
import subprocess
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import media as r

COLORS = {"white": "#FFFFFF", "red": "#FF3B30", "yellow": "#FFC53A", "orange": "#FF7A1A", "green": "#34C759",
          "blue": "#3B82F6", "black": "#111111"}
PEN = 0.0105          # stroke width, of the short side
SPEED = 2.4           # drawing speed, short sides per second
CHAR = 0.12           # seconds per written letter
LIFT = 0.05           # pen in the air between strokes
FADE, LOOK = 0.2, 0.35
SS = 2                # supersampling
SAFE = {"side": 0.11, "top": 0.14, "bottom": 0.78}  # 9:16 only: feed side crop + Reels UI

# Single-stroke capitals on a 4 x 6 grid, y down. "~" = a curve through the points, otherwise straight lines.
G = {
    "A": "0,6 2,0 4,6|.8,4 3.3,3.9", "B": "0,0 0,6|~0,.1 2.6,.2 2.9,1.6 1.8,2.8 .1,2.9|~.1,2.9 2.9,3.1 3.6,4.5 2.5,5.8 0,6",
    "C": "~3.6,1 2.4,.1 .8,.9 .1,3 .7,5.2 2.2,6 3.7,5.2", "D": "0,0 0,6|~0,.1 2.4,.5 3.7,2.8 2.8,5.2 0,6",
    "E": "3.2,0 0,0 0,6 3.3,6|0,2.9 2.6,2.8", "F": "3.3,0 0,0 0,6|0,2.9 2.6,2.8",
    "G": "~3.6,1 2.3,0 .7,.9 .1,3.2 .8,5.4 2.3,6 3.5,5 3.7,3.5|3.9,3.4 2.1,3.4", "H": "0,0 0,6|3.6,0 3.6,6|0,3.1 3.6,2.9",
    "I": "0,0 0,6", "J": "~3,0 3,4 2.6,5.5 1.4,6 .2,5", "K": "0,0 0,6|3.4,0 .1,3.2 3.6,6", "L": "0,0 0,6 3.2,5.9",
    "M": "0,6 .4,0 2.3,4 4.2,0 4.7,6", "N": "0,6 .1,0 3.5,6 3.6,0", "O": "~2,0 .5,1 0,3.1 .7,5.3 2.1,6 3.6,5 4,3 3.3,.8 1.9,0",
    "P": "0,0 0,6|~0,.1 2.7,.2 3.5,1.7 2.5,3.2 0,3.4", "Q": "~2,0 .5,1 0,3.1 .7,5.3 2.1,6 3.6,5 4,3 3.3,.8 1.9,0|2.5,4.2 4.2,6.5",
    "R": "0,0 0,6|~0,.1 2.7,.2 3.4,1.6 2.4,3.1 .1,3.3|1.4,3.3 3.6,6", "S": "~3.3,.8 2,0 .5,.7 .5,2.1 2,3 3.4,4 3.1,5.5 1.6,6 0,5.2",
    "T": "0,.1 4,0|2,.1 2,6", "U": "~0,0 .1,3.8 .8,5.6 2,6 3.2,5.5 3.7,3.8 3.7,0", "V": "0,0 1.9,6 3.8,0",
    "W": "0,0 1.2,6 2.5,1.8 3.8,6 5,0", "X": "0,0 3.6,6|3.6,0 0,6", "Y": "0,0 1.9,2.9|3.8,0 1.3,6", "Z": "0,.1 3.5,0 0,6 3.7,5.9",
    "0": "~1.8,0 .4,1.2 0,3.1 .5,5.1 1.8,6 3.1,5 3.6,3 3,1 1.7,0", "1": ".1,1.2 1.4,0 1.4,6",
    "2": "~.1,1.4 1,.1 2.6,.2 3.2,1.6 2.2,3.6 0,6|0,6 3.5,5.9", "3": "~.2,.7 1.8,0 3.1,1 2.6,2.5 1.2,2.9|~1.2,2.9 3,3.2 3.4,4.7 2.2,6 .1,5.4",
    "4": "2.4,0 0,4 3.8,3.9|2.7,2.4 2.7,6", "5": "3.2,0 .5,.1 .3,2.6|~.3,2.6 2.2,2.3 3.4,3.9 2.6,5.6 .1,5.8",
    "6": "~2.9,.1 1,1.6 .1,4 .9,5.8 2.4,5.8 3.3,4.4 2.2,3 .3,3.9", "7": "0,.1 3.5,0 1.2,6",
    "8": "~3,.9 1.6,0 .4,1.2 1.4,2.6 3,3.8 3,5.4 1.6,6 .2,5 .7,3.6 2.6,2.4 3.1,1", "9": "~3.2,1.6 2,0 .4,.7 .3,2.5 1.8,3.2 3.2,1.6|~3.2,1.4 3.1,4 2.3,6",
    ".": "0,5.8 .2,6", ",": ".4,5.5 0,6.7", "!": "0,0 0,4|0,5.8 .1,6", "?": "~0,1.1 1.2,0 2.7,.7 2.6,2.2 1.4,3.2 1.3,4.2|1.3,5.8 1.4,6",
    ":": "0,1.9 .1,2.1|0,4.9 .1,5.1", "'": ".2,0 0,1.4", "\"": ".2,0 0,1.4|1.2,0 1,1.4", "-": "0,3.1 2,3", "+": "0,3.2 3,3.1|1.5,1.6 1.5,4.7",
    "=": "0,2.2 2.8,2.1|0,4 2.8,3.9", "/": "2.6,0 0,6", "(": "~1.2,-.3 .1,2 .1,4.2 1.2,6.4", ")": "~0,-.3 1.1,2 1.1,4.2 0,6.4",
    "$": "~3.2,1.2 1.9,.5 .5,1.1 .6,2.4 2,3 3.3,3.9 3,5 1.6,5.5 0,4.8|1.8,-.4 1.7,6.5",
    "%": "3.6,0 .2,6|~.8,.2 0,1 .7,1.9 1.5,1 .8,.2|~3,4.1 2.2,5 2.9,5.9 3.8,5 3,4.1",
    "&": "~3.8,6 .9,2 1,.4 2.1,.1 2.6,1.2 .3,4 .7,5.8 2.2,5.8 3.7,3.6", "#": "1.3,.4 .7,5.6|3,.4 2.4,5.6|0,2.1 3.8,2|0,4.1 3.6,4",
    ">": "0,1.2 2.8,3 0,4.9", "<": "2.8,1.2 0,3 2.8,4.9", "→": "0,3.1 4.2,3|2.8,1.6 4.3,3 2.9,4.5", "@": "~2.8,2.2 1.6,2 1.2,3.4 2,4.2 2.9,3 3,2 3.1,4.2 4.2,3.6 4,1.2 2.2,.2 .4,1.6 .2,4.4 1.8,6 3.6,5.7",
}


# ------------------------------------------------------------ strokes (lists of points in pixels)

def smooth(p):
    """Catmull-Rom through the points."""
    p = np.asarray(p, float)
    if len(p) < 3:
        return p
    q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1:i + 3]
        t = np.linspace(0, 1, 14, endpoint=False)[:, None]
        out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.vstack(out + [p[-1:]])


def resample(p, step):
    p = np.asarray(p, float)
    d = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    n = max(2, int(d[-1] / step) + 1)
    s = np.linspace(0, d[-1], n)
    return np.stack([np.interp(s, d, p[:, 0]), np.interp(s, d, p[:, 1])], 1), d[-1]


def glyphs(text, x, y, h, rng, align="left"):
    """Handwritten caps: every letter a little different in size, height and slant."""
    k, out, cx = h / 6, [], 0.0
    rows = []
    for line in str(text).upper().split("\n"):
        cx, strokes = 0.0, []
        for ch in line:
            if ch == " ":
                cx += 2.7
                continue
            if ch not in G:
                sys.exit(f'marker can\'t write "{ch}" (in "{text}"): letters, digits and simple punctuation only')
            s, dy, sl = 1 + rng.normal(0, .07), rng.normal(0, .28), .07 + rng.normal(0, .04)
            wmax = 0
            for part in G[ch].split("|"):
                pts = np.array([[float(v) for v in q.split(",")] for q in part.lstrip("~").split()])
                wmax = max(wmax, pts[:, 0].max())
                pts = pts + rng.normal(0, .14, pts.shape)
                pts = smooth(pts) if part[0] == "~" else pts
                strokes.append(np.stack([cx + (pts[:, 0] + (6 - pts[:, 1]) * sl) * s, 6 + (pts[:, 1] - 6) * s + dy], 1))
            cx += wmax * s + 1.8 + rng.normal(0, .12)
        rows.append((strokes, max(0, cx - 1.35)))
    for n, (strokes, w) in enumerate(rows):
        off = {"left": 0, "center": -w / 2, "right": -w}[align]
        out += [s * k + [x + off * k, y + n * h * 1.55] for s in strokes]
    return out


def ellipse(x, y, rx, ry, rng, over=.35):
    """A hand-drawn loop: starts near the top, overshoots its start, never quite closes."""
    a0 = -2.0 + rng.normal(0, .2)
    t = np.linspace(0, 2 * math.pi + over, 40)
    drift = np.linspace(1.0, 1.0 + rng.uniform(.04, .1), 40)
    return np.stack([x + rx * drift * np.cos(a0 - t), y + ry * drift * np.sin(a0 - t)], 1)


def head(p, size):
    """The two-stroke arrow head for a line ending at p[-1]."""
    p = np.asarray(p, float)
    back = p[max(0, len(p) - 1 - max(1, int(len(p) * .12)))]
    a = math.atan2(*(p[-1] - back)[::-1])
    tip = p[-1]
    w = [tip - size * np.array([math.cos(a + s), math.sin(a + s)]) for s in (.55, -.55)]
    return [np.array([w[0], tip, w[1]])]


def bent(a, b, bend):
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    m = (a + b) / 2 + np.array([d[1], -d[0]]) * bend
    t = np.linspace(0, 1, 24)[:, None]
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * (2 * m - (a + b) / 2) + t ** 2 * b


# Little drawings on a 0-1 square (custom ones: {"type": "draw", "strokes": ["~.1,.2 .5,.5 ...", ...]})
ICONS = {
    "person": ["~.5,.02 .3,.1 .27,.3 .42,.46 .6,.44 .73,.28 .68,.09 .48,.02", "~.06,.98 .12,.72 .32,.57 .52,.54 .75,.6 .9,.74 .95,.98"],
    "phone": ["~.28,.02 .24,.1 .24,.9 .28,.98", ".28,.98 .72,.98", "~.72,.98 .76,.9 .76,.1 .72,.02", ".72,.02 .28,.02", ".42,.88 .58,.88"],
    "check": ["~.05,.55 .2,.68 .35,.9", ".35,.9 .95,.1"], "x": [".1,.1 .9,.9", ".9,.08 .08,.92"],
    "star": [".2,.97 .5,.03 .8,.97 .04,.38 .97,.37 .2,.97"],
    "heart": ["~.5,.28 .35,.08 .12,.12 .05,.38 .25,.68 .5,.95", "~.5,.28 .65,.08 .88,.12 .95,.38 .75,.68 .5,.95"],
    "bulb": ["~.38,.7 .33,.56 .17,.38 .24,.12 .5,.02 .76,.12 .83,.38 .67,.56 .62,.7", ".38,.7 .62,.7", ".39,.82 .61,.82", ".44,.94 .56,.94"],
    "eye": ["~.02,.5 .25,.25 .5,.18 .75,.25 .98,.5 .75,.75 .5,.82 .25,.75 .02,.5", "~.5,.35 .37,.43 .37,.58 .5,.65 .63,.57 .63,.42 .5,.35"],
    "camera": [".04,.25 .3,.25 .38,.12 .62,.12 .7,.25 .96,.25 .96,.88 .04,.88 .04,.25", "~.5,.36 .34,.46 .35,.66 .5,.75 .66,.65 .66,.46 .5,.36"],
    "play": ["~.5,.02 .15,.15 .02,.5 .15,.85 .5,.98 .85,.85 .98,.5 .85,.15 .5,.02", ".38,.28 .75,.5 .38,.72 .38,.28"],
    "smile": ["~.5,.02 .15,.15 .02,.5 .15,.85 .5,.98 .85,.85 .98,.5 .85,.15 .5,.02", ".35,.32 .35,.42", ".65,.32 .65,.42", "~.28,.6 .4,.75 .6,.75 .72,.6"],
    "sad": ["~.5,.02 .15,.15 .02,.5 .15,.85 .5,.98 .85,.85 .98,.5 .85,.15 .5,.02", ".35,.32 .35,.42", ".65,.32 .65,.42", "~.28,.75 .4,.62 .6,.62 .72,.75"],
    "paw": ["~.5,.48 .28,.68 .26,.9 .5,.86 .74,.9 .72,.68 .5,.48", "~.14,.36 .08,.5 .18,.58 .24,.46 .14,.36", "~.36,.1 .29,.26 .38,.38 .46,.24 .36,.1",
            "~.64,.1 .54,.24 .62,.38 .71,.26 .64,.1", "~.86,.36 .76,.46 .82,.58 .92,.5 .86,.36"],
    "page": [".15,.02 .85,.02 .85,.98 .15,.98 .15,.02", ".3,.25 .7,.25", ".3,.45 .7,.45", ".3,.65 .55,.65"],
}


def ring(x, y, r, ry=None, n=10):
    """A closed curve for the icon strings."""
    ry = ry or r
    return "~" + " ".join(f"{x + r * math.sin(i * 2 * math.pi / n):.3f},{y - ry * math.cos(i * 2 * math.pi / n):.3f}" for i in range(n + 1))


# Objects to draw instead of writing the noun (a picture first, a one-word label at most)
ICONS.update({
    "calendar": [".04,.14 .96,.14 .96,.96 .04,.96 .04,.14", ".04,.36 .96,.36", ".28,.03 .28,.23", ".72,.03 .72,.23", ".27,.36 .27,.96", ".5,.36 .5,.96",
                 ".73,.36 .73,.96", ".04,.56 .96,.56", ".04,.76 .96,.76"],
    "clock": [ring(.5, .5, .47), ".5,.5 .5,.2", ".5,.5 .7,.6", ".5,.04 .5,.1", ".96,.5 .9,.5", ".5,.96 .5,.9", ".04,.5 .1,.5"],
    "hourglass": [".15,.03 .85,.03", ".15,.97 .85,.97", "~.22,.03 .24,.25 .46,.5 .24,.75 .22,.97", "~.78,.03 .76,.25 .54,.5 .76,.75 .78,.97", "~.34,.9 .5,.74 .66,.9"],
    "ghost": ["~.12,.95 .1,.5 .16,.2 .5,.02 .84,.2 .9,.5 .88,.95", "~.88,.95 .76,.82 .63,.95 .5,.82 .37,.95 .24,.82 .12,.95", ring(.37, .36, .05, .08, 6), ring(.63, .36, .05, .08, 6),
              ring(.5, .58, .06, .08, 6)],
    "brain": ["~.5,.12 .36,.04 .22,.12 .1,.26 .12,.42 .03,.56 .12,.74 .26,.82 .36,.94 .5,.86", "~.5,.12 .64,.04 .78,.12 .9,.26 .88,.42 .97,.56 .88,.74 .74,.82 .64,.94 .5,.86",
              ".5,.12 .5,.86", "~.24,.3 .34,.28 .38,.4", "~.2,.6 .32,.54 .4,.64", "~.76,.3 .66,.28 .62,.4", "~.8,.6 .68,.54 .6,.64"],
    "rocket": ["~.5,.0 .32,.2 .29,.45 .34,.7", "~.5,.0 .68,.2 .71,.45 .66,.7", ".34,.7 .66,.7", ring(.5, .32, .09, n=8), "~.3,.48 .13,.64 .14,.82 .34,.68", "~.7,.48 .87,.64 .86,.82 .66,.68",
               "~.4,.74 .36,.86 .44,.84 .5,1 .56,.84 .64,.86 .6,.74"],
    "mountain": [".0,.97 .42,.25 .56,.5 .66,.38 1,.97", ".0,.97 1,.97", ".42,.25 .42,.0 .62,.07 .42,.14", ".3,.46 .38,.52 .44,.45 .52,.5"],
    "flag": [".2,1 .2,.02", "~.2,.05 .4,.0 .6,.1 .88,.05", ".88,.05 .86,.45", "~.86,.45 .6,.5 .4,.4 .2,.46"],
    "stairs": [".0,1 .0,.8 .25,.8 .25,.55 .5,.55 .5,.3 .75,.3 .75,.05 1,.05"],
    "bag": ["~.38,.26 .12,.5 .05,.78 .24,.96 .5,.98 .76,.96 .95,.78 .88,.5 .62,.26", ".36,.26 .64,.26", "~.38,.24 .28,.06 .42,.12 .5,.04 .58,.12 .72,.06 .62,.24",
            "~.6,.5 .48,.46 .4,.54 .5,.62 .6,.7 .5,.79 .38,.75", ".5,.41 .5,.85"],
    "bomb": [ring(.44, .62, .36), ".6,.28 .68,.2", "~.66,.22 .74,.08 .86,.14", ".92,.02 .9,.1", "1,.14 .93,.16", ".98,.3 .92,.22"],
    "house": [".0,.48 .5,.03 1,.48", ".13,.4 .13,.97 .87,.97 .87,.4", ".4,.97 .4,.65 .6,.65 .6,.97"],
    "gift": [".08,.36 .92,.36 .92,.97 .08,.97 .08,.36", ".5,.36 .5,.97", ".08,.6 .92,.6", "~.5,.35 .25,.05 .12,.2 .5,.35 .88,.2 .75,.05 .5,.35"],
    "target": [ring(.5, .5, .47), ring(.5, .5, .28), ring(.5, .5, .08, n=6)],
    "magnet": ["~.1,.05 .1,.5 .24,.84 .5,.95 .76,.84 .9,.5 .9,.05", "~.34,.05 .34,.45 .4,.62 .5,.67 .6,.62 .66,.45 .66,.05", ".1,.05 .34,.05", ".66,.05 .9,.05", ".1,.24 .34,.24", ".66,.24 .9,.24"],
    "lock": [".14,.44 .86,.44 .86,.97 .14,.97 .14,.44", "~.28,.44 .28,.18 .5,.03 .72,.18 .72,.44", ".5,.62 .5,.78"],
    "laptop": [".16,.1 .84,.1 .84,.68 .16,.68 .16,.1", ".16,.68 .02,.9 .98,.9 .84,.68"],
    "fire": ["~.5,.02 .62,.26 .84,.46 .84,.76 .64,.96 .36,.96 .16,.76 .2,.5 .34,.36 .4,.2 .5,.02", "~.5,.52 .62,.7 .58,.88 .42,.88 .38,.7 .5,.52"],
    "cloud": ["~.2,.8 .03,.66 .1,.46 .24,.42 .3,.2 .52,.14 .68,.3 .86,.34 .97,.54 .88,.76 .68,.8 .44,.84 .2,.8"],
    "sun": [ring(.5, .5, .24)] + [f"{.5 + .33 * math.cos(a * math.pi / 4):.2f},{.5 + .33 * math.sin(a * math.pi / 4):.2f} {.5 + .48 * math.cos(a * math.pi / 4):.2f},{.5 + .48 * math.sin(a * math.pi / 4):.2f}" for a in range(8)],
    "tangle": ["~.5,.5 .2,.3 .6,.08 .88,.4 .5,.82 .1,.6 .3,.14 .8,.2 .76,.72 .3,.9 .08,.4 .5,.04 .94,.5 .6,.94 .2,.74 .4,.34 .74,.46 .56,.7 .24,.5 .56,.22 .9,.64"],
    "burst": [".5,.0 .5,.2", ".85,.15 .72,.28", "1,.5 .8,.5", ".85,.85 .72,.72", ".5,1 .5,.8", ".15,.85 .28,.72", "0,.5 .2,.5", ".15,.15 .28,.28"],
})

# Stick people in thirds: head, body and legs each a third of the height; eyes and a mouth, never a nose.
# A pose is the body (neck, hip), two arms and two legs on a 0-1 square.
POSES = {
    "stand": [".5,.34 .5,.66", ".5,.43 .3,.62", ".5,.43 .7,.62", ".5,.66 .36,.98 .29,.98", ".5,.66 .64,.98 .71,.98"],
    "cheer": [".5,.34 .5,.66", ".5,.45 .2,.22", ".5,.45 .8,.22", ".5,.66 .34,.98 .27,.98", ".5,.66 .66,.98 .73,.98"],
    "point": [".5,.34 .5,.66", ".5,.44 .9,.34", ".5,.44 .34,.62", ".5,.66 .36,.98 .29,.98", ".5,.66 .64,.98 .71,.98"],
    "shrug": [".5,.34 .5,.66", ".5,.44 .3,.54 .17,.38", ".5,.44 .7,.54 .83,.38", ".5,.66 .36,.98 .29,.98", ".5,.66 .64,.98 .71,.98"],
    "run": ["~.54,.34 .5,.5 .44,.66", ".53,.43 .72,.54 .86,.42", ".53,.43 .32,.48 .24,.64", ".44,.66 .68,.74 .62,.95 .72,.95", ".44,.66 .34,.84 .1,.86"],
    "push": ["~.45,.34 .4,.5 .34,.66", ".43,.43 .86,.4", ".43,.43 .84,.5", ".34,.66 .5,.8 .42,.98 .5,.98", ".34,.66 .12,.98 .05,.95"],
    "sit": [".5,.34 .5,.7", ".5,.45 .72,.6", ".5,.45 .68,.66", ".5,.7 .76,.7 .76,.98 .85,.98", ".5,.7 .7,.73 .68,.98"],
}
MOODS = {  # eyes, then mouth, round a head centred on 0,0 with radius 1
    "happy": ["-.35,-.28 -.35,-.08", ".35,-.28 .35,-.08", "~-.48,.22 -.2,.5 .2,.5 .48,.22"],
    "sad": ["-.35,-.22 -.35,-.02", ".35,-.22 .35,-.02", "~-.42,.56 -.18,.3 .18,.3 .42,.56"],
    "flat": ["-.35,-.22 -.35,-.02", ".35,-.22 .35,-.02", "-.35,.4 .35,.36"],
    "shock": ["-.35,-.3 -.35,-.1", ".35,-.3 .35,-.1", ring(0, .4, .2, .24, 8)],
    "angry": ["-.55,-.4 -.2,-.18", ".55,-.4 .2,-.18", "~-.42,.56 -.18,.34 .18,.34 .42,.56"],
    "dead": ["-.52,-.35 -.18,-.01", "-.18,-.35 -.52,-.01", ".18,-.35 .52,-.01", ".52,-.35 .18,-.01", "-.32,.42 .32,.4"],
    "none": [],
}


def parse(st):
    p = np.array([[float(v) for v in q.split(",")] for q in st.lstrip("~").split()])
    return smooth(p) if st[0] == "~" else p


def shape(it, W, H, rng):
    """An item as strokes in frame pixels."""
    u, t = min(W, H), it["type"]
    xy = lambda p: np.array([p[0] * W, p[1] * H], float)
    X, Y = (it.get("x", 0) * W, it.get("y", 0) * H)
    tail = it.get("head", .045) * u
    if t == "text":                             # x, y = top of the first line at the align point
        h = it.get("size", .06) * u
        s = glyphs(it["text"], X, Y, h, rng, it.get("align", "left"))
        if it.get("underline"):
            p = np.vstack(s)
            y = p[:, 1].max() + h * .38
            s.append(smooth([[p[:, 0].min() - h * .1, y], [p[:, 0].mean(), y - h * .05], [p[:, 0].max() + h * .15, y - h * .1]]))
        return s
    if t == "circle":                           # r, ry (defaults to r)
        return [ellipse(X, Y, it["r"] * u, it.get("ry", it["r"]) * u, rng)]
    if t == "num":                              # a circled number
        h = it.get("size", .06) * u
        g = glyphs(it["n"], 0, 0, h, rng)
        c = np.vstack(g)
        mid = (c.min(0) + c.max(0)) / 2
        return [ellipse(X, Y, h * .95, h * .95, rng)] + [s - mid + [X, Y] for s in g]
    if t == "arrow":                            # from, to, bend (-.4 to .4)
        p = bent(xy(it["from"]), xy(it["to"]), it.get("bend", .12))
        return [p] + head(p, tail)
    if t == "line":                             # pts, smooth, arrow
        p = np.array([xy(q) for q in it["pts"]])
        p = smooth(p) if it.get("smooth") else p
        return [p] + (head(p, tail) if it.get("arrow") else [])
    if t == "journey":                          # the bumpy "reality" line, from → to; bumps 0-1
        a, b = xy(it["from"]), xy(it["to"])
        n = it.get("n", 13)
        f = np.linspace(0, 1, n)
        f[1:-1] += rng.uniform(-.38, .38, n - 2) / (n - 1)   # uneven steps, or it reads as a sine wave
        f = f[:, None]
        p = a + (b - a) * np.hstack([f, f ** it.get("power", 1.25)])
        z = np.array([0] + [(-1) ** i * rng.choice([.3, .7, 1.2, 1.9]) * rng.uniform(.8, 1.2) for i in range(n - 2)] + [0])
        p[:, 1] += z * it.get("bumps", .5) * .16 * abs(b[1] - a[1])
        p = smooth(p)
        return [p] + (head(p, tail) if it.get("arrow", True) else [])
    if t == "box":                              # x, y = top left; w, h are 0-1 of the frame
        w, h = it["w"] * W, it["h"] * H
        j = lambda: rng.normal(0, .006 * u, 2)
        a, b, c, d = [np.array(q) + j() for q in ([X, Y], [X + w, Y], [X + w, Y + h], [X, Y + h])]
        return [np.array([a, b, c, d, a + [0, -.012 * u]])]
    if t == "table":                            # box + cols/rows; w, h are 0-1 of the frame
        w, h, c, n = it["w"] * W, it["h"] * H, it.get("cols", 2), it.get("rows", 2)
        s = [np.array([[X, Y], [X + w, Y], [X + w, Y + h], [X, Y + h], [X, Y]])]
        s += [np.array([[X + w * i / c, Y], [X + w * i / c, Y + h]]) for i in range(1, c)]
        return s + [np.array([[X, Y + h * i / n], [X + w, Y + h * i / n]]) for i in range(1, n)]
    if t == "bars":                             # x, y = left end of the floor; w, h 0-1 of the frame; values
        w, h, v = it["w"] * W, it["h"] * H, it["values"]
        s, bw = [np.array([[X, Y], [X + w, Y]])], w / len(v)
        for i, q in enumerate(v):
            a, b, top = X + bw * (i + .2), X + bw * (i + .8), Y - h * q / max(v)
            s.append(np.array([[a, Y], [a, top], [b, top], [b, Y]]))
        return s
    if t == "scribble":                         # a zig-zag strike-out from → to
        a, b = xy(it["from"]), xy(it["to"])
        n, amp = it.get("n", 9), it.get("size", .03) * u
        p = [a + (b - a) * i / (n - 1) + [rng.normal(0, amp * .3), (-1) ** i * amp * rng.uniform(.7, 1.3)] for i in range(n)]
        return [smooth(p)]
    if t == "stick":                            # x, y = centre; size = height; pose, mood, flip
        h, pose, mood = it.get("size", .24) * u, it.get("pose", "stand"), it.get("mood", "happy")
        if pose not in POSES or mood not in MOODS:
            sys.exit(f"stick: pose is one of {', '.join(POSES)}; mood is one of {', '.join(MOODS)}")
        body = [parse(q) for q in POSES[pose]]
        c = body[0][0] - [0, .17]
        s = [ellipse(*c, .16, .165, rng, .2)] + [parse(q) * .16 + c for q in MOODS[mood]] + body
        s = [(q - .5) * [-1 if it.get("flip") else 1, 1] * h + [X, Y] for q in s]
        if it.get("label"):
            lh = it.get("label_size", .04) * u
            s += glyphs(it["label"], X, Y + h / 2 + lh * .5, lh, rng, "center")
        return s
    if t == "draw" or t in ICONS:               # x, y = centre; size = height
        h = it.get("size", .12) * u
        s = [(parse(q) - .5) * h + [X, Y] for q in (it["strokes"] if t == "draw" else ICONS[t])]
        if it.get("label"):
            lh = it.get("label_size", .04) * u
            s += glyphs(it["label"], X, Y + h / 2 + lh * .7, lh, rng, "center")
        return s
    sys.exit(f'unknown item type "{t}". Types: text circle num arrow line journey box table bars scribble stick draw {" ".join(ICONS)}')


# ------------------------------------------------------------ the plan on the output clock

def build(plan, words, W, H, total):
    u, boards, warn = min(W, H), [], []
    for bi, b in enumerate(plan["boards"]):
        a = r.when(b["at"], words, total)
        z = r.when(b.get("until", "end"), words, total, end=True)
        if z <= a:
            sys.exit(f"board {bi}: until ({z:.1f}s) is before at ({a:.1f}s)")
        if boards and a < boards[-1]["b"] - .01:
            sys.exit(f"board {bi} starts at {a:.1f}s, before board {bi - 1} ends ({boards[-1]['b']:.1f}s)")
        items, clock = [], a + .05
        for ii, it in enumerate(b["items"]):
            rng = np.random.default_rng(zlib.crc32(json.dumps([bi, ii, it], sort_keys=True).encode()))
            strokes, doodle = [], it["type"] in ICONS or it["type"] in ("stick", "draw")
            base = .18 * it.get("size", .06) if it["type"] == "text" else PEN  # letters: pen scales with size
            if doodle:                             # small doodles get a finer pen, or they clog
                base *= min(1, max(.5, it.get("size", .24 if it["type"] == "stick" else .12) / .2))
            for si, s in enumerate(shape(it, W, H, rng)):
                p, n = resample(s, 2.5 * u / 1080)
                if len(p) > 12 and it["type"] != "text":  # a hand's slow wobble
                    k = max(3, len(p) // 45)
                    q = np.linspace(0, 1, k)
                    p = p + np.stack([np.interp(np.linspace(0, 1, len(p)), q, rng.normal(0, .0017 * u, k)) for _ in "xy"], 1)
                k = max(3, len(p) // 25)           # pressure: lighter where the pen lands and leaves
                wv = np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, k), 1 + rng.normal(0, .07, k))
                e = min(len(p) // 3, 8) or 1
                wv[:e] *= np.linspace(.78, 1, e)
                wv[-e:] *= np.linspace(1, .7, e)
                if doodle:
                    face_n = len(MOODS[it.get("mood", "happy")]) if it["type"] == "stick" else 0
                    body_n = 1 + face_n + 5 if it["type"] == "stick" else len(it["strokes"] if it["type"] == "draw" else ICONS[it["type"]])
                    if si >= body_n:               # its label
                        wv = wv * max(.0055, .16 * it.get("label_size", .04)) / base
                    elif 0 < si <= face_n:
                        wv = wv * .62
                strokes.append((p, wv, n))
            at = r.when(it["at"], words, total) if it.get("at") is not None else clock
            if it.get("pre"):
                at, dur = a, 0
            else:
                if at < a - .01 or at > z:
                    sys.exit(f"board {bi} item {ii} ({it['type']}) is at {at:.1f}s, outside its board ({a:.1f}-{z:.1f}s)")
                ln = sum(n for _, _, n in strokes)
                dur = it.get("dur") or (max(.25, CHAR * len(str(it["text"]).replace(" ", "")) + (.25 if it.get("underline") else 0))
                                        if it["type"] == "text" else min(2.2, max(.25, ln / u / SPEED + LIFT * len(strokes))))
                clock = at + dur + .08
                if at + dur > z - .3:
                    warn.append(f"board {bi} item {ii} ({it['type']} {it.get('text', '')!r}) finishes at {at + dur:.1f}s, board clears at {z:.1f}s")
            # each stroke's own time window, pen lifts between
            ln, t, spans = sum(n for _, _, n in strokes) or 1, at, []
            lift = min(LIFT, dur * .35 / max(1, len(strokes)))
            for _, _, n in strokes:
                d = (dur - lift * (len(strokes) - 1)) * n / ln
                spans.append((t, t + d))
                t += d + lift
            col = it.get("color", "white")
            col = COLORS.get(col, col)
            if not (col.startswith("#") and len(col) == 7):
                sys.exit(f"unknown colour {col}: use {', '.join(COLORS)} or #RRGGBB")
            bgr = tuple(int(col[i:i + 2], 16) for i in (5, 3, 1))
            width = (min(max(base, .0075), .022) if it["type"] == "text" else base) * it.get("pen", 1) * u
            end = r.when(it["until"], words, total, end=True) if it.get("until") is not None else 1e9
            allp = np.vstack([s[0] for s in strokes])
            items.append({"strokes": strokes, "spans": spans, "bgr": bgr, "w": width, "a": at, "b": end, "type": it["type"],
                          "name": f"board {bi} item {ii} ({it['type']} {it.get('text', it.get('label', ''))!r})",
                          "box": (*(allp.min(0) - width / 2), *(allp.max(0) + width / 2))})
        boards.append({"a": a, "b": z, "look": b.get("look", "color"), "dim": float(b.get("dim", 0)), "items": items})
    return boards, warn


def shown(it, t):
    """How many points of each stroke are down at time t."""
    if t < it["a"] - 1e-6 or t >= it["b"]:
        return None
    out = []
    for (p, _, _), (a, b) in zip(it["strokes"], it["spans"]):
        f = 1.0 if t >= b else 0.0 if t <= a else (t - a) / (b - a)
        out.append(int(round(len(p) * f)))
    return out


def ink(cv, it, done, now):
    """Add points done..now of every stroke (opaque, supersampled; downscaling does the anti-aliasing)."""
    col = (*it["bgr"], 255)
    for (p, wv, _), a, b in zip(it["strokes"], done, now):
        q = np.round(p * SS * 16).astype(int)
        for i in range(max(0, a - 1), b):
            rad = it["w"] * wv[i] * SS / 2
            cv2.circle(cv, tuple(map(int, q[i])), int(rad * 16), col, -1, cv2.LINE_8, 4)
            if i:
                cv2.line(cv, tuple(map(int, q[i - 1])), tuple(map(int, q[i])), col, max(1, int(round(rad * 2))), cv2.LINE_8, 4)


class Canvas:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.blank = np.zeros((H, W, 4), np.uint8)
        self.reset()

    def reset(self):
        self.cv = np.zeros((self.H * SS, self.W * SS, 4), np.uint8)
        self.state, self.img = {}, self.blank

    def frame(self, board, t):
        """Straight-alpha BGRA of the board at t."""
        want = {i: s for i, it in enumerate(board["items"]) if (s := shown(it, t))}
        if any(i not in want for i in self.state):  # something popped off: redraw the rest
            self.reset()
        if want != self.state:
            for i, s in want.items():
                ink(self.cv, board["items"][i], self.state.get(i, [0] * len(s)), s)
            self.state = want
            m = cv2.resize(self.cv, (self.W, self.H), interpolation=cv2.INTER_AREA)
            # colour bleeds a few pixels past the ink, so chroma subsampling has no dark edge
            f = cv2.blur(m.astype(np.float32), (7, 7))
            rgb = np.where(m[..., 3:] > 8, m[..., :3].astype(np.float32) * 255 / np.maximum(m[..., 3:], 1),
                           f[..., :3] * 255 / np.maximum(f[..., 3:], .01))
            self.img = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), m[..., 3]])
        k = min(1, max(0, (board["b"] - t) / FADE))
        if k >= 1:
            return self.img
        o = self.img.copy()
        o[..., 3] = (o[..., 3] * k).astype(np.uint8)
        return o


def look_filter(boards):
    """The take itself: soft black and white, and/or a dim, eased in and out with the boards (back-to-back ones join)."""
    def env(amount):
        spans = []
        for b in boards:
            v = amount(b)
            if not v:
                continue
            if spans and b["a"] - spans[-1][1] < .6 and abs(spans[-1][2] - v) < .001:
                spans[-1][1] = b["b"]
            else:
                spans.append([b["a"], b["b"], v])
        return "+".join(f"{v}*clip((t-{a - .1:.3f})/{LOOK},0,1)*clip(({b + .15:.3f}-t)/{LOOK},0,1)" for a, b, v in spans)
    bw, dim = env(lambda b: 1 if b["look"] == "bw" else 0), env(lambda b: b["dim"])
    if not bw and not dim:
        return "null"
    bw, dim = bw or "0", dim or "0"
    # hue, not eq, for the desaturation: eq rounds near-grey chroma down and everything goes green
    return (f"hue=s='1-0.92*min(1,{bw})',eq=eval=frame:contrast='1-0.22*min(1,{bw})-0.35*({dim})'"
            f":brightness='-0.05*min(1,{bw})-0.4*({dim})'")


# ------------------------------------------------------------ checks and stills

def grab(src, t, W, H, vf="null"):
    for back in (0, .1, .25, .5):  # audio can outlast the picture, so a time near the end may have no frame
        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{max(0, t - back):.3f}", "-i", str(src), "-frames:v", "1", "-vf", vf,
                              "-pix_fmt", "bgr24", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        if raw:
            return np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy()
    sys.exit(f"no video frame at {t:.2f}s in {src}")


def face(img):
    fc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    k = 480 / min(img.shape[:2])
    g = cv2.cvtColor(cv2.resize(img, None, fx=k, fy=k), cv2.COLOR_BGR2GRAY)
    f = fc.detectMultiScale(g, 1.1, 6, minSize=(70, 70))
    return tuple(float(v) / k for v in max(f, key=lambda q: q[2] * q[3])) if len(f) else None


def check(boards, src, W, H):
    warn = []
    for b in boards:
        ts = np.arange(b["a"] + .2, b["b"], max(1.0, (b["b"] - b["a"]) / 12))
        faces = [(t, f) for t in ts if (f := face(grab(src, t, W, H)))]
        for n, it in enumerate(b["items"]):
            x0, y0, x1, y1 = it["box"]
            if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
                warn.append(f"{it['name']} runs off the frame")
            elif H > W and (x0 < SAFE["side"] * W or x1 > (1 - SAFE["side"]) * W or y0 < SAFE["top"] * H or y1 > SAFE["bottom"] * H):
                warn.append(f"{it['name']} is outside the Reels safe area (x {x0 / W:.2f}-{x1 / W:.2f}, y {y0 / H:.2f}-{y1 / H:.2f})")
            if it["type"] in ("text", "num", "table"):
                hit = [t for t, (x, y, w, h) in faces if it["a"] <= t < it["b"] and x0 < x + w * .9 and x1 > x + w * .1 and y0 < y + h and y1 > y + h * .12]
                if hit:
                    warn.append(f"{it['name']} is on the face at {', '.join(f'{t:.1f}s' for t in hit[:4])}")
                for o in b["items"][:n]:
                    if o["type"] in ("text", "num") and min(o["b"], it["b"]) > max(o["a"], it["a"]) and \
                            x0 < o["box"][2] and x1 > o["box"][0] and y0 < o["box"][3] and y1 > o["box"][1]:
                        warn.append(f"{it['name']} overlaps {o['name']}")
    return warn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--grid", nargs="+", type=float, metavar="T")
    ap.add_argument("--preview", nargs="*", type=float, metavar="T", help="stills at these seconds (default: each board's end)")
    a = ap.parse_args()
    pp = Path(a.plan).expanduser().resolve()
    plan = json.loads(pp.read_text())
    path = lambda v: (lambda q: q if q.is_absolute() else pp.parent / q)(Path(v).expanduser())
    src, out = path(plan["source"]), path(plan.get("out", Path(plan["source"]).stem + "-marker.mp4"))
    W, H, total = r.probe(src)
    stills = pp.parent / "work"
    if a.grid or a.preview is not None:
        stills.mkdir(exist_ok=True)
    if a.grid:
        for t in a.grid:
            im = grab(src, t, W, H)
            for i in range(1, 10):
                c = (0, 255, 255) if i == 5 else (200, 200, 200)
                cv2.line(im, (W * i // 10, 0), (W * i // 10, H), c, 2)
                cv2.line(im, (0, H * i // 10), (W, H * i // 10), c, 2)
                for p in ((W * i // 10 + 4, 30), (4, H * i // 10 - 6)):
                    cv2.putText(im, f".{i}", p, 0, 1, (0, 0, 255), 3)
            if f := face(im):
                x, y, w, h = map(int, f)
                cv2.rectangle(im, (x, y), (x + w, y + h), (0, 255, 0), 4)
                print(f"{t:.1f}s face x {x / W:.2f}-{(x + w) / W:.2f}  y {y / H:.2f}-{(y + h) / H:.2f}")
            cv2.imwrite(str(stills / f"{pp.stem}-grid-{t:g}.png"), im)
            print(stills / f"{pp.stem}-grid-{t:g}.png")
        return
    trc = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer,r_frame_rate",
                          "-of", "json", str(src)], capture_output=True, text=True, check=True).stdout
    st = json.loads(trc)["streams"][0]
    if st.get("color_transfer") in ("arib-std-b67", "smpte2084"):
        sys.exit("HDR source: export the cut as SDR (Rec.709 H.264) first, then draw on that")
    if out.resolve() == src.resolve():
        sys.exit("out is the same file as source")
    if not plan.get("words"):
        sys.exit('plan needs "words": transcribe the source with engine/transcribe.py')
    words = json.loads(path(plan["words"]).read_text())
    boards, warn = build(plan, words, W, H, total)
    for w in warn + check(boards, src, W, H):
        print("  warning:", w)
    cv, vf = Canvas(W, H), look_filter(boards)
    if a.preview is not None:
        for n, t in enumerate(a.preview or [b["b"] - FADE - .05 for b in boards]):
            b = next((b for b in boards if b["a"] <= t < b["b"]), None)
            im = grab(src, t, W, H, f"setpts=PTS+{t:.3f}/TB,{vf}").astype(np.float32)
            if b:
                cv.reset()
                o = cv.frame(b, t).astype(np.float32)
                im += (o[..., :3] - im) * o[..., 3:] / 255
            f = stills / f"{pp.stem}-preview-{t:.1f}.png"
            cv2.imwrite(str(f), im.astype(np.uint8))
            print(f)
        return
    num, den = map(int, st["r_frame_rate"].split("/"))
    fps = num / den
    if fps > 61:
        sys.exit(f"odd frame rate {fps}: re-encode the source first")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".part.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", f"{num}/{den}", "-i", "-",
           "-filter_complex", f"[0:v]fps={num}/{den}:start_time=0,format=yuv420p,{vf}[v];"
           f"[1:v]scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[d];[v][d]overlay=eof_action=pass,format=yuv420p[o]",
           "-map", "[o]", "-map", "0:a?", "-c:a", "copy", "-c:v", "libx264", "-crf", "17", "-preset", "medium",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", str(tmp)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cur, blank = None, cv.blank.tobytes()
    try:
        for n in range(int(min(total, boards[-1]["b"] + .2) * fps) + 1):
            t = n / fps
            b = next((b for b in boards if b["a"] <= t < b["b"]), None)
            if b is not cur:
                cv.reset()
                cur = b
            p.stdin.write(cv.frame(b, t).data if b else blank)
        p.stdin.close()
    except BrokenPipeError:
        pass
    if p.wait():
        sys.exit("ffmpeg failed")
    tmp.replace(out)
    print(out)


if __name__ == "__main__":
    from heavy import guard; guard()                  # one heavy job at a time
    main()
