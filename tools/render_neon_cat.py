#!/usr/bin/env python3
"""Render the 'neon-cat' (Atomic Neon Cat) skin: all 19 state sheets.

A neon-sign cat drawn in Cherenkov-blue glass tubes, with an electron orbiting
its belly. The body tubes sit in the blue hue band (~204 deg) on purpose, so
atom_inject.js mood recolouring (angry red / sad grey) still works on it, and
the eyes are near-black 6-8 px blobs so the angry/sad eye tilt finds them.

Every state has its own cat gag:
  idle       sits, blinks, tail sways, ear twitch
  listening  ears perked, head tilt, sound waves
  thinking   eyes up, thought bubbles with a spinning atom
  typing     pounding a neon keyboard
  working    kneading biscuits on a glowing cushion
  exploring  sweeping a magnifying glass
  running    chasing a laser dot
  delegating batting a yarn ball off-screen
  asking     neon "?" sign, head tilt, paw raised
  watching   tracking a neon moth
  done       neon check mark draws itself, sparkles
  happy      purring, floating hearts
  dance      rainbow disco neon, music notes
  sad        ears flat, tear, personal rain cloud
  angry      red neon, puffed fur, hiss, steam
  error      broken neon sign: flicker, sparks, hazard symbol
  canceled   knocks a mug off the table (smug)
  tired      low battery loaf, sweat drop
  closed     curled-up sleeping loaf, dimmed neon, Zzz

Usage:
  python3 tools/render_neon_cat.py               # all 19 states
  python3 tools/render_neon_cat.py idle dance    # specific states
  python3 tools/render_neon_cat.py --preview out.png   # also write a contact sheet

Needs only Pillow (asset authoring only; nothing here ships at runtime).
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import random
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "neon-cat"

FW, FH, COLS = 150, 120, 10
S = 4  # supersampling factor
TAU = 2.0 * math.pi

SKIN_META = {
    "name": "Atomic Neon Cat",
    "tagline": "Cherenkov-blue neon tubes · nine half-lives",
    "accent": "#22d3ee",
    "order": 0,
}

# state -> (frames, [loop start, loop end], ms per frame). Matches the timing
# of the other skins so crossfades and dwell times behave the same.
SPEC: Dict[str, Tuple[int, Tuple[int, int], int]] = {
    "idle": (30, (0, 29), 100),
    "listening": (30, (0, 29), 100),
    "thinking": (44, (7, 36), 100),
    "typing": (50, (7, 36), 100),
    "working": (40, (5, 34), 100),
    "exploring": (40, (5, 34), 100),
    "running": (40, (5, 34), 100),
    "delegating": (40, (5, 34), 100),
    "asking": (36, (4, 29), 100),
    "watching": (30, (0, 29), 100),
    "done": (36, (0, 35), 100),
    "happy": (36, (0, 35), 100),
    "dance": (40, (5, 34), 65),
    "sad": (42, (6, 35), 100),
    "angry": (42, (6, 35), 100),
    "error": (30, (0, 29), 100),
    "canceled": (30, (0, 29), 100),
    "tired": (30, (0, 29), 100),
    "closed": (30, (0, 29), 100),
}

Color = Tuple[int, int, int]
Pt = Tuple[float, float]

TUBE_HUE = 204.0
FILL: Color = (14, 28, 58)          # hue ~218: inside the mood-recolour band
UNLIT: Color = (58, 66, 84)         # neon glass with the power off
EYE: Color = (8, 10, 18)
MAGENTA: Color = (255, 70, 205)
GREEN: Color = (130, 255, 96)       # uranium glass
YELLOW: Color = (255, 226, 80)
PINK: Color = (255, 120, 185)
RED: Color = (255, 60, 70)
WHITE: Color = (236, 246, 255)
ORANGE: Color = (255, 150, 50)


# --- small math helpers -----------------------------------------------------

def hsv(h: float, s: float, v: float) -> Color:
    r, g, b = colorsys.hsv_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return (round(r * 255), round(g * 255), round(b * 255))


def mix(a: Color, b: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))  # type: ignore[return-value]


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def pulse(p: float, center: float, width: float) -> float:
    """1 at `center`, falling to 0 at +-width (periodic in p over [0,1))."""
    d = abs(((p - center + 0.5) % 1.0) - 0.5)
    return smooth(1.0 - d / width) if d < width else 0.0


def rot(pt: Pt, origin: Pt, deg: float) -> Pt:
    a = math.radians(deg)
    x, y = pt[0] - origin[0], pt[1] - origin[1]
    return (origin[0] + x * math.cos(a) - y * math.sin(a), origin[1] + x * math.sin(a) + y * math.cos(a))


def ellipse_pts(cx: float, cy: float, rx: float, ry: float, n: int = 64,
                a0: float = 0.0, a1: float = TAU) -> List[Pt]:
    return [(cx + rx * math.cos(a0 + (a1 - a0) * i / (n - 1)), cy + ry * math.sin(a0 + (a1 - a0) * i / (n - 1)))
            for i in range(n)]


def rgba(c: Color, a: float = 1.0) -> Tuple[int, int, int, int]:
    return (c[0], c[1], c[2], max(0, min(255, round(255 * a))))


# --- drawing ------------------------------------------------------------------

class Layer:
    """An RGBA layer drawn in 1x frame coordinates, rendered at S x."""

    def __init__(self) -> None:
        self.img = Image.new("RGBA", (FW * S, FH * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    @staticmethod
    def _s(pts: Sequence[Pt]) -> List[Tuple[float, float]]:
        return [(x * S, y * S) for x, y in pts]

    def line(self, pts: Sequence[Pt], color: Color, w: float, a: float = 1.0, caps: bool = True) -> None:
        if len(pts) < 2:
            return
        c = rgba(color, a)
        ww = max(1, round(w * S))
        self.d.line(self._s(pts), fill=c, width=ww, joint="curve")
        if caps:
            r = ww / 2.0
            for x, y in (pts[0], pts[-1]):
                self.d.ellipse((x * S - r, y * S - r, x * S + r, y * S + r), fill=c)

    def poly(self, pts: Sequence[Pt], fill: Optional[Color] = None, a: float = 1.0) -> None:
        self.d.polygon(self._s(pts), fill=rgba(fill, a) if fill else None)

    def circle(self, c: Pt, r: float, fill: Optional[Color] = None, outline: Optional[Color] = None,
               w: float = 1.0, a: float = 1.0) -> None:
        box = ((c[0] - r) * S, (c[1] - r) * S, (c[0] + r) * S, (c[1] + r) * S)
        self.d.ellipse(box, fill=rgba(fill, a) if fill else None,
                       outline=rgba(outline, a) if outline else None,
                       width=max(1, round(w * S)) if outline else 0)

    def ellipse(self, c: Pt, rx: float, ry: float, fill: Optional[Color] = None, a: float = 1.0) -> None:
        box = ((c[0] - rx) * S, (c[1] - ry) * S, (c[0] + rx) * S, (c[1] + ry) * S)
        self.d.ellipse(box, fill=rgba(fill, a) if fill else None)


class Frame:
    def __init__(self, hue: float, sat: float, power: float) -> None:
        self.back = Layer()     # behind the cat, glows
        self.cat = Layer()      # silhouettes in painter's order
        self.glow = Layer()     # copy of tube outlines, source of the cat glow
        self.face = Layer()     # dark eyes, blush: no glow
        self.detail = Layer()   # neon face details, glows
        self.front = Layer()    # orbit front half and props, glows
        self.power = power
        lit = hsv(hue, sat, 1.0)
        self.tube = mix(UNLIT, lit, power)
        self.core = mix(UNLIT, mix(lit, WHITE, 0.62), power)

    def neon(self, c: Color) -> Color:
        """Dim any accent colour by the sign's power level."""
        return mix(UNLIT, c, self.power)

    def silhouette(self, pts: Sequence[Pt], w: float = 1.7) -> None:
        """Neon-outlined filled shape: thick colour, thin core, then the fill on top."""
        closed = list(pts) + [pts[0]]
        self.cat.line(closed, self.tube, w * 2.0)
        self.glow.line(closed, self.tube, w * 2.0)
        self.cat.line(closed, self.core, w * 0.9)
        self.cat.poly(pts, FILL)

    def tube_line(self, pts: Sequence[Pt], w: float = 2.2, layer: Optional[Layer] = None,
                  fill: Color = FILL) -> None:
        """A hollow neon tube stroke (outline colour around a dark core)."""
        lay = layer or self.cat
        lay.line(pts, self.tube, w * 2.0)
        self.glow.line(pts, self.tube, w * 2.0)
        lay.line(pts, self.core, w * 1.35)
        lay.line(pts, fill, w * 0.9)

    def render(self) -> Image.Image:
        size = (FW * S, FH * S)
        out = Image.new("RGBA", size, (0, 0, 0, 0))
        g1 = Image.alpha_composite(self.back.img, self.glow.img)
        g2 = Image.alpha_composite(self.detail.img, self.front.img)
        for src, radii in ((g1, ((3.0 * S, 0.9), (7.0 * S, 0.65))), (g2, ((2.2 * S, 0.8), (5.5 * S, 0.5)))):
            for radius, strength in radii:
                glow = src.filter(ImageFilter.GaussianBlur(radius))
                a = glow.getchannel("A").point(lambda v, k=strength * (0.25 + 0.75 * self.power): min(255, int(v * k * 1.6)))
                glow.putalpha(a)
                out = Image.alpha_composite(out, glow)
            if src is g1:
                out = Image.alpha_composite(out, self.back.img)
                out = Image.alpha_composite(out, self.cat.img)
        out = Image.alpha_composite(out, self.face.img)
        out = Image.alpha_composite(out, self.detail.img)
        out = Image.alpha_composite(out, self.front.img)
        return out.resize((FW, FH), Image.LANCZOS)


# --- the cat ------------------------------------------------------------------

NEUTRAL = dict(
    cx=75.0, yoff=0.0, head_dy=0.0, lean=0.0, tilt=0.0, sq=1.0,
    ear_l=0.0, ear_r=0.0, ear_len=1.0,
    eyes="open", look=(0.0, 0.0), blink=1.0, eye_scale=1.0,
    mouth="w", blush=0.0, whisk=0.0,
    tail_curl=-13.0, tail_sway=0.0, tail_phase=0.0, tail_w=2.1, tail_base=0.0,
    paw_l=(0.0, 0.0), paw_r=(0.0, 0.0),
    hue=TUBE_HUE, sat=0.86, power=1.0,
    orbit=0.0, orbit_a=1.0, spikes=0.0, loaf=0.0,
)


def pose(**kw) -> dict:
    p = dict(NEUTRAL)
    p.update(kw)
    return p


def blend(target: dict, e: float) -> dict:
    """Interpolate numeric pose values from NEUTRAL toward `target` by e (0..1)."""
    out = dict(target)
    for k, v0 in NEUTRAL.items():
        v1 = target.get(k, v0)
        if isinstance(v0, float) and isinstance(v1, (int, float)):
            out[k] = lerp(v0, float(v1), e)
        elif isinstance(v0, tuple) and isinstance(v1, tuple):
            out[k] = tuple(lerp(a, b, e) for a, b in zip(v0, v1))
        elif e < 0.5 and k in ("eyes", "mouth"):
            out[k] = v0
    return out


class Cat:
    """Geometry for one pose; draws itself onto a Frame."""

    def __init__(self, p: dict) -> None:
        self.p = p
        loaf = p["loaf"]
        self.cx = p["cx"]
        self.foot = 115.0
        self.by = lerp(97.0, 104.5, loaf) + p["yoff"] * 0.6
        self.brx = lerp(21.0, 31.0, loaf) * p["sq"]
        self.bry = lerp(18.5, 12.0, loaf) / p["sq"]
        self.hx = self.cx + p["lean"]
        self.hy = lerp(66.0, 81.0, loaf) + p["yoff"] + p["head_dy"]
        self.neck = (self.hx, self.hy + 16.0)

    def H(self, x: float, y: float) -> Pt:
        """Head-local offset -> frame coords (applies the head tilt)."""
        return rot((self.hx + x, self.hy + y), self.neck, self.p["tilt"])

    # body ----------------------------------------------------------------
    def body_pts(self) -> List[Pt]:
        pts = []
        n = 72
        sp = self.p["spikes"]
        for i in range(n):
            t = TAU * i / n
            r = 1.0
            if sp > 0 and math.sin(t) < 0:
                tri = abs(((t * 11.0 / TAU) % 1.0) - 0.5) * 2.0
                r += sp * 0.16 * (-math.sin(t)) * tri
            x = self.cx + self.brx * r * math.cos(t)
            y = self.by + self.bry * r * math.sin(t)
            pts.append((x, min(y, self.foot)))
        return pts

    def tail_pts(self, frame_p: float) -> List[Pt]:
        p = self.p
        x, y = self.cx + self.brx * 0.78, self.foot - 4.0 - p["tail_base"]
        ang = -8.0
        pts = [(x, y)]
        for k in range(9):
            ang += p["tail_curl"] + p["tail_sway"] * math.sin(p["tail_phase"] * TAU + k * 0.55)
            seg = 4.6
            x += seg * math.cos(math.radians(ang))
            y += seg * math.sin(math.radians(ang))
            pts.append((x, y))
        return pts

    # head ----------------------------------------------------------------
    def head_pts(self) -> List[Pt]:
        return [self.H(x, y) for x, y in ellipse_pts(0, 0, 24.0, 19.0, 72)[:-1]]

    def ear(self, side: int) -> Tuple[List[Pt], List[Pt]]:
        p = self.p
        th1, th2, tht = (-160.0, -106.0, -127.0)
        if side > 0:
            th1, th2, tht = -180.0 - th2, -180.0 - th1, -180.0 - tht
        rx, ry = 24.0, 19.0
        b1 = (rx * math.cos(math.radians(th1)), ry * math.sin(math.radians(th1)))
        b2 = (rx * math.cos(math.radians(th2)), ry * math.sin(math.radians(th2)))
        tip = (33.0 * math.cos(math.radians(tht)), 33.0 * math.sin(math.radians(tht)) + 2.0)
        m = ((b1[0] + b2[0]) / 2.0, (b1[1] + b2[1]) / 2.0)
        L = p["ear_len"]
        tip = (m[0] + (tip[0] - m[0]) * L, m[1] + (tip[1] - m[1]) * L)
        tip = rot(tip, m, (p["ear_r"] if side > 0 else -p["ear_l"]))
        outer = [b1, tip, b2]
        ib1 = (lerp(b1[0], b2[0], 0.24), lerp(b1[1], b2[1], 0.24) + 1.5)
        ib2 = (lerp(b1[0], b2[0], 0.76), lerp(b1[1], b2[1], 0.76) + 1.5)
        itip = (lerp(m[0], tip[0], 0.7), lerp(m[1], tip[1], 0.7))
        return [self.H(*q) for q in outer], [self.H(*q) for q in (ib1, itip, ib2)]

    # paws ----------------------------------------------------------------
    def paw_pts(self, side: int) -> List[Pt]:
        off = self.p["paw_r"] if side > 0 else self.p["paw_l"]
        spread = lerp(9.5, 13.0, self.p["loaf"])
        c = (self.cx + side * spread + off[0], self.foot - 3.2 + off[1])
        return ellipse_pts(c[0], c[1], 5.6, 3.6, 28)[:-1]

    def paw_raised(self, side: int) -> bool:
        off = self.p["paw_r"] if side > 0 else self.p["paw_l"]
        return off[1] < -3.0

    # eyes ----------------------------------------------------------------
    def draw_eye(self, f: Frame, side: int) -> None:
        p = self.p
        mode = p["eyes"]
        lx, ly = p["look"]
        sc = p["eye_scale"]
        ex, ey = side * 9.0 + lx, -0.5 + ly
        c = self.H(ex, ey)
        w, h = 3.6 * sc, 4.2 * sc
        core = f.core
        if mode == "open" and p["blink"] < 0.3:
            mode = "closed_line"
        if mode in ("open", "wide", "angry", "sad", "sleepy"):
            if mode == "wide":
                w, h = w * 1.18, h * 1.18
            hh = h * (p["blink"] if mode == "open" else 1.0)
            pts = [self.H(ex + w * math.cos(t), ey + hh * math.sin(t))
                   for t in [TAU * i / 32 for i in range(32)]]
            f.face.poly(pts, EYE)
            rim = pts + [pts[0]]
            f.detail.line(rim, f.neon(GREEN), 0.55, a=0.85)
            # lids: cover part of the eye with fur
            if mode == "sleepy":
                cut = [self.H(ex - w - 1, ey - h - 1), self.H(ex + w + 1, ey - h - 1),
                       self.H(ex + w + 1, ey + 0.4), self.H(ex - w - 1, ey + 0.4)]
                f.face.poly(cut, FILL)
                f.detail.line([self.H(ex - w, ey + 0.4), self.H(ex + w, ey + 0.4)], core, 0.8)
            elif mode in ("angry", "sad"):
                inner_low = (mode == "angry")
                hi_y, lo_y = ey - h - 1, ey - h * 0.15
                xin, xout = ex - side * (w + 1), ex + side * (w + 1)
                y_in, y_out = (lo_y, hi_y) if inner_low else (hi_y, lo_y)
                cut = [self.H(xin, ey - h - 2), self.H(xout, ey - h - 2), self.H(xout, y_out), self.H(xin, y_in)]
                f.face.poly(cut, FILL)
                f.detail.line([self.H(xin, y_in - 0.6), self.H(xout, y_out - 0.6)],
                              f.neon(RED) if mode == "angry" else core, 0.9)
            if mode != "sleepy":
                gx, gy = ex - w * 0.38, ey - h * 0.42 * (p["blink"] if mode == "open" else 1.0)
                f.detail.circle(self.H(gx, gy), 0.95 * sc, fill=WHITE)
                if mode == "wide":
                    f.detail.circle(self.H(ex + w * 0.35, ey + h * 0.35), 0.5, fill=WHITE)
        elif mode in ("closed", "closed_line"):
            # content curve (like a smile), used for sleeping/blinks
            arc = [self.H(ex + w * math.cos(t), ey + 0.5 + 1.8 * math.sin(t))
                   for t in [math.pi * i / 10 for i in range(11)]]
            f.detail.line(arc, core, 0.95)
        elif mode == "happy":
            arc = [self.H(ex + w * math.cos(t), ey + 1.0 - 2.6 * math.sin(t))
                   for t in [math.pi * i / 10 for i in range(11)]]
            f.detail.line(arc, core, 1.0)
        elif mode == "x":
            r = 2.8
            f.detail.line([self.H(ex - r, ey - r), self.H(ex + r, ey + r)], f.neon(PINK), 0.9)
            f.detail.line([self.H(ex - r, ey + r), self.H(ex + r, ey - r)], f.neon(PINK), 0.9)
        elif mode == "heart":
            heart(f.detail, c, 3.8 * sc, f.neon(PINK), fill=True)

    # mouth ---------------------------------------------------------------
    def draw_face(self, f: Frame) -> None:
        p = self.p
        H = self.H
        core = f.core
        # nose
        f.detail.poly([H(-1.9, 6.0), H(1.9, 6.0), H(0, 8.0)], f.neon(MAGENTA))
        m = p["mouth"]
        if m in ("w", "blep", "smile"):
            k = 1.35 if m == "smile" else 1.0
            f.detail.line([H(0, 8.0), H(0, 9.3)], core, 0.6)
            for s in (-1, 1):
                f.detail.line([H(0, 9.3), H(s * 1.4 * k, 10.9 * (0.98 if k > 1 else 1)), H(s * 3.3 * k, 9.9)], core, 0.6)
            if m == "blep":
                f.face.poly([H(-1.3, 10.0), H(1.3, 10.0), H(1.2, 12.4), H(0, 13.2), H(-1.2, 12.4)], PINK)
        elif m == "o":
            f.face.ellipse(H(0, 11.0), 1.8, 1.9, EYE)
            f.detail.line(ellipse_pts(*H(0, 11.0), 1.9, 2.0, 18), core, 0.5)
        elif m == "hiss":
            pts = [H(-4.2, 9.0), H(4.2, 9.0), H(2.6, 13.4), H(-2.6, 13.4)]
            f.face.poly(pts, EYE)
            f.detail.line(pts + [pts[0]], f.neon(RED), 0.6)
            f.detail.poly([H(-3.0, 9.1), H(-1.8, 9.1), H(-2.4, 11.4)], WHITE)
            f.detail.poly([H(3.0, 9.1), H(1.8, 9.1), H(2.4, 11.4)], WHITE)
        elif m == "frown":
            f.detail.line([H(-3.2, 11.6), H(-1.2, 10.0), H(1.2, 10.0), H(3.2, 11.6)], core, 0.6)
        elif m == "flat":
            f.detail.line([H(-2.6, 10.4), H(2.6, 10.4)], core, 0.6)
        # whiskers
        wk = p["whisk"]
        for s in (-1, 1):
            for j, (dy0, dy1) in enumerate(((4.0, 1.5 - wk), (6.0, 6.2), (8.0, 10.5 + wk))):
                f.detail.line([H(s * 14.0, dy0), H(s * 31.0, dy1)], mix(core, WHITE, 0.3), 0.45, a=0.9)
        if p["blush"] > 0.01:
            for s in (-1, 1):
                f.face.ellipse(H(s * 15.5, 6.8), 3.6, 2.0, PINK, a=0.55 * p["blush"])

    # electron orbit ---------------------------------------------------------
    def orbit(self, f: Frame) -> None:
        p = self.p
        if p["orbit_a"] <= 0.02:
            return
        cx, cy = self.cx, self.by - 1.0 + (6.0 if p["loaf"] > 0.5 else 0.0)
        rx, ry, tilt = 54.0, 10.5, -11.0
        pts = []
        for i in range(73):
            t = TAU * i / 72
            pts.append((t, rot((cx + rx * math.cos(t), cy + ry * math.sin(t)), (cx, cy), tilt)))
        ring = mix(f.tube, WHITE, 0.25)
        back = [q for t, q in pts if math.sin(t) <= 0.05]
        front = [q for t, q in pts if math.sin(t) >= -0.05]
        f.back.line(back, ring, 0.55, a=0.45 * p["orbit_a"])
        f.front.line(front, ring, 0.55, a=0.6 * p["orbit_a"])
        for k, col in enumerate((GREEN, MAGENTA)):
            t = p["orbit"] * TAU + k * math.pi
            q = rot((cx + rx * math.cos(t), cy + ry * math.sin(t)), (cx, cy), tilt)
            lay = f.front if math.sin(t) > 0 else f.back
            lay.circle(q, 2.1, fill=f.neon(col), a=p["orbit_a"])
            lay.circle(q, 0.9, fill=WHITE, a=p["orbit_a"])

    # all together ------------------------------------------------------------
    def draw(self, f: Frame, frame_p: float) -> None:
        self.orbit(f)
        f.tube_line(self.tail_pts(frame_p), self.p["tail_w"])
        f.silhouette(self.body_pts())
        for s in (-1, 1):
            if not self.paw_raised(s):
                self.paw(f, s)
        # head + ears as one silhouette group: outlines first, then fills
        ears = [self.ear(-1), self.ear(1)]
        shapes = [self.head_pts()] + [e[0] for e in ears]
        for shp in shapes:
            closed = list(shp) + [shp[0]]
            f.cat.line(closed, f.tube, 3.4)
            f.glow.line(closed, f.tube, 3.4)
        for shp in shapes:
            closed = list(shp) + [shp[0]]
            f.cat.line(closed, f.core, 1.5)
        for shp in shapes:
            f.cat.poly(shp, FILL)
        for _, inner in ears:
            f.detail.line(inner, f.neon(MAGENTA), 0.8)
        # collar with a tiny atom tag
        col = [self.H(x, 16.2 + 1.6 * math.cos(x / 16.0 * math.pi / 2)) for x in [i - 13.0 for i in range(27)]]
        f.detail.line(col, f.neon(MAGENTA), 0.9)
        tag = self.H(0, 19.6)
        f.detail.circle(tag, 1.9, fill=f.neon(YELLOW))
        f.face.circle(tag, 0.8, fill=EYE)
        for s in (-1, 1):
            self.draw_eye(f, s)
        self.draw_face(f)
        for s in (-1, 1):
            if self.paw_raised(s):
                self.paw(f, s)

    def paw(self, f: Frame, side: int) -> None:
        pts = self.paw_pts(side)
        f.silhouette(pts, 1.25)
        cx = sum(x for x, _ in pts) / len(pts)
        cy = sum(y for _, y in pts) / len(pts)
        for dx in (-1.6, 1.6):
            f.detail.line([(cx + dx, cy + 0.3), (cx + dx, cy + 2.6)], f.core, 0.45, a=0.8)


# --- props --------------------------------------------------------------------

def heart(lay: Layer, c: Pt, r: float, color: Color, fill: bool = False, w: float = 0.8, a: float = 1.0) -> None:
    pts = []
    for i in range(40):
        t = TAU * i / 40
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((c[0] + x * r / 16.0, c[1] + y * r / 16.0))
    if fill:
        lay.poly(pts, color, a=a)
    else:
        lay.line(pts + [pts[0]], color, w, a=a)


def note(lay: Layer, c: Pt, color: Color, a: float = 1.0) -> None:
    lay.ellipse(c, 2.0, 1.5, color, a=a)
    lay.line([(c[0] + 1.7, c[1]), (c[0] + 1.7, c[1] - 8.0), (c[0] + 5.0, c[1] - 6.5)], color, 0.8, a=a, caps=False)


def atom_symbol(lay: Layer, c: Pt, r: float, spin: float, color: Color, a: float = 1.0) -> None:
    for k in range(3):
        ang = spin * 360.0 + k * 60.0
        pts = [rot((c[0] + r * math.cos(t), c[1] + r * 0.36 * math.sin(t)), c, ang)
               for t in [TAU * i / 30 for i in range(31)]]
        lay.line(pts, color, 0.55, a=a)
    lay.circle(c, r * 0.18, fill=YELLOW, a=a)


def trefoil(lay: Layer, c: Pt, r: float, color: Color, a: float = 1.0) -> None:
    lay.circle(c, r, fill=color, a=a)
    for k in range(3):
        a0 = math.radians(-90 + k * 120 - 30)
        a1 = math.radians(-90 + k * 120 + 30)
        wedge = [c] + [(c[0] + r * 0.82 * math.cos(a0 + (a1 - a0) * i / 8), c[1] + r * 0.82 * math.sin(a0 + (a1 - a0) * i / 8))
                       for i in range(9)]
        lay.poly(wedge, EYE, a=a)
    lay.circle(c, r * 0.22, fill=EYE, a=a)
    lay.circle(c, r * 0.12, fill=color, a=a)


def zzz(lay: Layer, c: Pt, size: float, color: Color, a: float) -> None:
    s = size
    lay.line([(c[0], c[1]), (c[0] + s, c[1]), (c[0], c[1] + s), (c[0] + s, c[1] + s)], color, 0.75, a=a)


def spark(lay: Layer, c: Pt, r: float, color: Color, a: float = 1.0) -> None:
    for k in range(4):
        ang = math.radians(45 * k)
        lay.line([(c[0] - r * math.cos(ang), c[1] - r * math.sin(ang)), (c[0] + r * math.cos(ang), c[1] + r * math.sin(ang))],
                 color, 0.6 if k % 2 else 0.8, a=a)


def drop(lay: Layer, c: Pt, r: float, color: Color, a: float = 1.0) -> None:
    pts = [(c[0], c[1] - r * 2.0)]
    pts += [(c[0] + r * math.cos(t), c[1] + r * math.sin(t)) for t in [math.pi * i / 12 - 0.1 for i in range(14)]]
    lay.poly(pts, color, a=a)


# --- states ----------------------------------------------------------------------
# Each state: fn(p, e, i) -> (pose dict, props fn(frame, cat) or None)
#   p: loop phase in [0,1) (periodic over the loop range)
#   e: intro/outro envelope 0..1
#   i: raw frame index

def st_idle(p, e, i):
    blink = 1.0 - 0.95 * pulse(p, 0.72, 0.045)
    twitch = 18.0 * pulse(p, 0.3, 0.05)
    return pose(yoff=0.8 * math.sin(TAU * p), blink=blink, ear_l=twitch, tail_sway=4.0, tail_phase=p,
                orbit=p), None


def st_listening(p, e, i):
    tilt = 9.0 * math.sin(TAU * p)
    pz = pose(tilt=tilt * e, ear_len=lerp(1.0, 1.12, e), ear_l=-6 * e, ear_r=-6 * e, look=(1.0 * e, -1.0 * e),
              eyes="wide" if e > 0.5 else "open", tail_sway=3.0, tail_phase=p, orbit=p, whisk=1.0 * e)

    def props(f, cat):
        for s in (-1, 1):
            base = cat.H(s * 30.0, -12.0)
            for k in range(3):
                ph = (p * 2 + k / 3.0) % 1.0
                r = 3 + ph * 8
                a = (1 - ph) * e
                arc = [(base[0] + s * r * math.cos(t), base[1] + r * math.sin(t)) for t in [(-0.7 + 1.4 * j / 10) for j in range(11)]]
                f.front.line(arc, f.neon(GREEN), 0.6, a=a)
    return pz, props


def st_thinking(p, e, i):
    pz = pose(tilt=-8.0 * e, look=(-1.6 * e, -2.0 * e), eyes="open", tail_sway=7.0, tail_phase=p * 2,
              mouth="flat" if e > 0.5 else "w", orbit=p * 0.5, ear_r=8 * e, paw_l=(4 * e, -18 * e))

    def props(f, cat):
        for k, (dx, dy, r) in enumerate(((22, -20, 1.6), (28, -27, 2.4), (36, -36, 0))):
            if r:
                show = smooth((e * 3) - k) * (0.7 + 0.3 * math.sin(TAU * p * 2 + k))
                f.front.circle(cat.H(dx, dy), r, outline=f.core, w=0.6, a=show)
        c = (cat.hx + 38, cat.hy - 40)
        bub = smooth(e * 3 - 2)
        if bub > 0:
            f.front.circle(c, 11.5 * bub, outline=f.core, w=0.7, a=bub)
            atom_symbol(f.front, c, 8.0 * bub, p * 2, f.neon(GREEN), a=bub)
    return pz, props


def st_typing(p, e, i):
    k = math.sin(TAU * p * 10)
    up_l = max(0.0, k) * 3.5
    up_r = max(0.0, -k) * 3.5
    pz = pose(look=(0, 2.2 * e), eyes="open", head_dy=1.5 * e, paw_l=(1 * e, (-6 - up_l) * e),
              paw_r=(-1 * e, (-6 - up_r) * e), yoff=0.4 * abs(k) * e, tail_sway=5.0, tail_phase=p * 3,
              orbit=p * 2, mouth="w")

    def props(f, cat):
        a = e
        x0, x1, y0, y1 = cat.cx - 26, cat.cx + 26, 106.5, 116.0
        kb = [(x0 + 3, y0), (x1 - 3, y0), (x1, y1), (x0, y1)]
        f.front.poly(kb, FILL, a=0.85 * a)
        f.front.line(kb + [kb[0]], f.neon(MAGENTA), 0.8, a=a)
        rng = random.Random(i // 2)
        for row in range(2):
            for col in range(9):
                kx = x0 + 6 + col * 5.0 + row * 1.5
                ky = y0 + 3.0 + row * 3.8
                lit = rng.random() < 0.22
                f.front.ellipse((kx, ky), 1.5, 1.0, f.neon(GREEN) if lit else mix(f.tube, FILL, 0.45), a=a)
        for s in (-1, 1):
            cat.paw(f, s)  # paws above the keyboard
        # flying code glyphs
        for j in range(3):
            ph = (p * 3 + j / 3.0) % 1.0
            gx = cat.cx + (j - 1) * 20 + 4 * math.sin(ph * 6)
            gy = 104 - ph * 40
            ga = (1 - ph) * e * 0.9
            if j == 1:
                f.front.line([(gx - 2, gy - 2), (gx - 4, gy), (gx - 2, gy + 2)], f.neon(GREEN), 0.6, a=ga)
                f.front.line([(gx + 2, gy - 2), (gx + 4, gy), (gx + 2, gy + 2)], f.neon(GREEN), 0.6, a=ga)
            else:
                f.front.line([(gx - 1.5, gy - 2.5), (gx, gy - 2.5), (gx, gy + 2.5)], f.neon(YELLOW), 0.6, a=ga)
    return pz, props


def st_working(p, e, i):
    k = math.sin(TAU * p * 5)
    pz = pose(eyes="sleepy" if e > 0.5 else "open", mouth="w", blush=0.6 * e,
              paw_l=(0, (-1.5 - 2.5 * max(0, k)) * e), paw_r=(0, (-1.5 - 2.5 * max(0, -k)) * e),
              yoff=0.6 * abs(k) * e, tilt=3.0 * k * e, tail_sway=3.0, tail_phase=p * 2, orbit=p)

    def props(f, cat):
        cush = ellipse_pts(cat.cx, 116.5, 30.0, 3.2, 40)
        f.back.poly(cush, mix(FILL, MAGENTA, 0.25), a=e)
        f.front.line(cush[20:], f.neon(MAGENTA), 0.9, a=e)
        # purr lines
        for s in (-1, 1):
            for j in range(2):
                ph = (p * 5 + j * 0.5) % 1.0
                x = cat.hx + s * (30 + 4 * ph)
                y = cat.hy + 14 - j * 6
                wav = [(x + s * q * 1.2, y + 0.9 * math.sin(q * 1.7 + ph * 6)) for q in range(6)]
                f.front.line(wav, f.neon(PINK), 0.55, a=e * (1 - ph))
        if pulse(p * 5 % 1.0, 0.1, 0.12) > 0:
            spark(f.front, (cat.cx + 22, 104), 2.5, f.neon(YELLOW), a=e * pulse(p * 5 % 1.0, 0.1, 0.12))
    return pz, props


def st_exploring(p, e, i):
    sw = math.sin(TAU * p)
    pz = pose(look=(2.2 * sw * e, 0.8 * e), lean=3.0 * sw * e, tilt=5.0 * sw * e, eyes="wide" if e > 0.5 else "open",
              paw_r=(6 * e + 4 * sw * e, -20 * e), ear_l=-5 * e * sw, ear_r=5 * e * sw, tail_sway=6.0, tail_phase=p,
              orbit=p, mouth="o" if e > 0.5 else "w")

    def props(f, cat):
        if e < 0.05:
            return
        pc = cat.paw_pts(1)
        px = sum(x for x, _ in pc) / len(pc)
        py = sum(y for _, y in pc) / len(pc)
        lc = (cat.hx + 22 * sw + 4, cat.hy + 4)
        lc = (lerp(px, lc[0], e), lerp(py, lc[1], e))
        f.front.line([(px, py - 1), (lerp(px, lc[0], 0.75), lerp(py, lc[1], 0.75))], f.neon(ORANGE), 1.3, a=e)
        f.front.circle(lc, 7.0, fill=(160, 230, 255), a=0.22 * e)
        f.front.circle(lc, 7.0, outline=f.neon(YELLOW), w=1.0, a=e)
        f.front.line([(lc[0] - 3.5, lc[1] - 2.0), (lc[0] - 1.5, lc[1] - 4.0)], WHITE, 0.6, a=e)
    return pz, props


def st_running(p, e, i):
    dx = 26.0 * math.sin(TAU * p) + 6.0 * math.sin(TAU * p * 3)
    dy = 3.0 * math.sin(TAU * p * 2)
    wig = math.sin(TAU * p * 15) * 1.2
    pz = pose(look=(lerp(0, dx / 12.0, e), 2.2 * e), lean=dx * 0.12 * e, tilt=dx * 0.25 * e, cx=75.0 + wig * e,
              eyes="wide" if e > 0.5 else "open", ear_l=-10 * e, ear_r=-10 * e, tail_sway=16.0 * e + 2,
              tail_phase=p * 5, orbit=p * 3, yoff=-0.8 * abs(math.sin(TAU * p * 15)) * e,
              paw_l=(0, -2.5 * max(0, math.sin(TAU * p * 5)) * e), mouth="o" if e > 0.5 else "w")

    def props(f, cat):
        c = (75 + dx * 1.2, 117.0 - dy * 0.3)
        f.front.circle(c, 3.2, fill=RED, a=0.35 * e)
        f.front.circle(c, 1.5, fill=(255, 120, 120), a=e)
        f.front.circle(c, 0.6, fill=WHITE, a=e)
    return pz, props


def st_delegating(p, e, i):
    wind = smooth(p / 0.22) * (1 - smooth((p - 0.22) / 0.08))
    swat = pulse(p, 0.27, 0.07)
    pz = pose(paw_r=((6 - 4 * wind + 10 * swat) * e, (-4 - 6 * wind - 3 * swat) * e), lean=(2 * swat - 1.5 * wind) * e,
              look=(2.0 * e, 1.6 * e) if p < 0.3 else (2.2 * e, 0.6 * e), eyes="wide" if (0.24 < p < 0.5 and e > 0.5) else "open",
              tail_sway=5.0, tail_phase=p, orbit=p, ear_r=8 * swat * e, mouth="smile" if p > 0.45 and e > 0.5 else "w")

    def props(f, cat):
        start = (cat.cx + 30, 111.0)
        if p < 0.3:
            c, a, spin = start, 1.0, 0.0
        elif p < 0.82:
            q = (p - 0.3) / 0.52
            c, a, spin = (start[0] + q * 60, start[1] - 3 * math.sin(q * math.pi * 3) * (1 - q)), 1.0, q * 4
        else:
            q = (p - 0.82) / 0.18
            c, a, spin = (start[0], start[1] - (1 - q) * 30), smooth(q), 0.0
        a *= e
        f.front.circle(c, 4.6, fill=mix(FILL, PINK, 0.35), a=a)
        f.front.circle(c, 4.6, outline=f.neon(PINK), w=0.8, a=a)
        for k in range(3):
            ang = spin * 360 + k * 60
            ln = [rot((c[0] - 4.2, c[1]), c, ang), rot((c[0] + 4.2, c[1]), c, ang)]
            f.front.line(ln, f.neon(PINK), 0.45, a=a)
        if 0.3 <= p < 0.82:
            thread = [(start[0] + 3 + j * (c[0] - start[0]) / 8, 114 + 0.8 * math.sin(j)) for j in range(9)]
            f.front.line(thread, f.neon(PINK), 0.4, a=a * 0.8)
    return pz, props


def st_asking(p, e, i):
    wave = math.sin(TAU * p * 2)
    pz = pose(tilt=13.0 * e, eyes="wide" if e > 0.5 else "open", ear_l=-8 * e, ear_r=10 * e, ear_len=lerp(1, 1.1, e),
              paw_r=(5 * e + 1.5 * wave * e, -24 * e), tail_sway=4.0, tail_phase=p, orbit=p, mouth="o" if e > 0.5 else "w",
              look=(1.0 * e, -0.8 * e))

    def props(f, cat):
        a = e * (0.75 + 0.25 * (1 if (i // 3) % 4 else 0))
        bob = 1.5 * math.sin(TAU * p * 2)
        c = (cat.hx - 30, cat.hy - 33 + bob)
        q = [(c[0] - 4.5, c[1] - 3), (c[0] - 3.5, c[1] - 7), (c[0], c[1] - 8.5), (c[0] + 4, c[1] - 6.5),
             (c[0] + 3.8, c[1] - 2.5), (c[0], c[1] + 0.5), (c[0], c[1] + 3.5)]
        f.front.line(q, f.neon(YELLOW), 1.3, a=a)
        f.front.circle((c[0], c[1] + 7.5), 1.2, fill=f.neon(YELLOW), a=a)
    return pz, props


def st_watching(p, e, i):
    mx = 40.0 * math.sin(TAU * p)
    my = 14.0 * math.sin(TAU * p * 2)
    moth = (75.0 + mx, 40.0 + my)
    pz = pose(look=(mx / 18.0, my / 14.0 - 0.6), tilt=mx * 0.12, ear_l=mx * 0.25, ear_r=-mx * 0.25 * -1,
              tail_sway=2.0 + 6.0 * pulse(p * 4 % 1.0, 0.5, 0.2), tail_phase=p * 4, orbit=p, mouth="w",
              eyes="open", whisk=1.0)

    def props(f, cat):
        flap = abs(math.sin(TAU * p * 15))
        f.front.ellipse(moth, 1.2, 1.8, f.neon(YELLOW))
        for s in (-1, 1):
            f.front.ellipse((moth[0] + s * 2.6, moth[1] - 0.8), 2.4, 1.0 + 1.6 * flap, f.neon(WHITE), a=0.8)
        for j in range(1, 6):
            q = p - j * 0.012
            tx, ty = 75.0 + 40.0 * math.sin(TAU * q), 40.0 + 14.0 * math.sin(TAU * q * 2)
            f.front.circle((tx, ty), 0.5, fill=f.neon(YELLOW), a=0.5 - j * 0.08)
    return pz, props


def st_done(p, e, i):
    hop = max(0.0, math.sin(TAU * p * 2)) * 2.0 if p < 0.5 else 0.0
    pz = pose(eyes="happy", mouth="smile", blush=0.7, yoff=-hop, paw_r=(6, -22 + 2 * math.sin(TAU * p * 3)),
              tail_curl=-16.0, tail_sway=6.0, tail_phase=p * 2, orbit=p * 2, ear_len=1.06)

    def props(f, cat):
        prog = smooth(p / 0.35)
        c = (cat.hx - 32, cat.hy - 26)
        full = [(c[0] - 7, c[1]), (c[0] - 2, c[1] + 5.5), (c[0] + 8, c[1] - 7)]
        if prog < 0.45:
            t = prog / 0.45
            pts = [full[0], (lerp(full[0][0], full[1][0], t), lerp(full[0][1], full[1][1], t))]
        else:
            t = (prog - 0.45) / 0.55
            pts = [full[0], full[1], (lerp(full[1][0], full[2][0], t), lerp(full[1][1], full[2][1], t))]
        f.front.line(pts, f.neon(GREEN), 1.6)
        for k, (sx, sy, ph) in enumerate(((cat.hx + 30, cat.hy - 30, 0.1), (cat.hx - 44, cat.hy - 6, 0.45), (cat.hx + 36, cat.hy + 4, 0.75))):
            a = pulse(p, ph, 0.12)
            if a > 0:
                spark(f.front, (sx, sy), 3.2 * a, f.neon(YELLOW), a=a)
    return pz, props


def st_happy(p, e, i):
    jit = 0.45 * math.sin(TAU * p * 18)
    pz = pose(eyes="happy", mouth="smile" if (i // 6) % 3 else "blep", blush=1.0, cx=75 + jit, tilt=4 * math.sin(TAU * p),
              tail_curl=-17.0, tail_sway=7.0, tail_phase=p * 2, orbit=p * 2, ear_l=-4, ear_r=-4)

    def props(f, cat):
        for j in range(4):
            ph = (p * 2 + j / 4.0) % 1.0
            x = cat.cx + (-28, 30, -16, 22)[j] + 3 * math.sin(ph * 7 + j)
            y = 86 - ph * 70
            a = smooth(ph * 5) * (1 - smooth((ph - 0.7) / 0.3))
            heart(f.front, (x, y), 3.2 + j % 2, f.neon(PINK), fill=(j % 2 == 0), a=a)
    return pz, props


def st_dance(p, e, i):
    beat = math.sin(TAU * p * 4)
    sway = math.sin(TAU * p * 2)
    up = abs(beat)
    hue = TUBE_HUE + 360.0 * p * e
    pz = pose(cx=75 + 6 * sway * e, yoff=-3.0 * up * e, tilt=12 * sway * e, sq=1.0 + 0.05 * (1 - up) * e,
              eyes="happy" if e > 0.5 else "open", mouth="smile", blush=0.6 * e,
              paw_l=(-3 * e, -18 * max(0, sway) * e), paw_r=(3 * e, -18 * max(0, -sway) * e),
              ear_l=10 * sway * e, ear_r=-10 * sway * e, tail_sway=14.0 * e, tail_phase=p * 2, orbit=p * 4, hue=hue, sat=0.9)

    def props(f, cat):
        for j in range(3):
            ph = (p * 2 + j / 3.0) % 1.0
            x = 75 + (-40, 38, -30)[j] + 4 * math.sin(ph * 8)
            y = 70 - ph * 50
            a = e * smooth(ph * 4) * (1 - smooth((ph - 0.7) / 0.3))
            note(f.front, (x, y), f.neon(hsv(hue + 120 * j, 0.8, 1.0)), a=a)
        # disco floor glints
        for k in range(5):
            x = 75 + (k - 2) * 22
            lit = (int(p * 16) + k) % 3 == 0
            f.back.ellipse((x, 117.5), 8.5, 1.6, hsv(hue + 72 * k, 0.85, 1.0), a=(0.55 if lit else 0.15) * e)
    return pz, props


def st_sad(p, e, i):
    pz = pose(eyes="sad" if e > 0.5 else "open", mouth="frown" if e > 0.5 else "w", ear_l=-38 * e, ear_r=-38 * e,
              ear_len=lerp(1, 0.9, e), head_dy=3.5 * e, tilt=-4 * e, look=(0, 1.2 * e), tail_curl=lerp(-13, -2, e),
              tail_sway=1.0, tail_phase=p, sat=lerp(0.86, 0.4, e), power=lerp(1, 0.78, e), orbit=p * 0.5,
              orbit_a=lerp(1, 0.4, e), sq=lerp(1, 1.04, e))

    def props(f, cat):
        ph = p
        tx, ty = cat.H(-10.5, 3.5 + ph * 14)
        drop(f.front, (tx, ty), 1.5, f.neon((120, 200, 255)), a=e * (1 - smooth((ph - 0.8) / 0.2)))
        # rain cloud
        c = (cat.hx + 2, cat.hy - 42 + 1.0 * math.sin(TAU * p))
        cloud = [(c[0] - 12, c[1] + 3), (c[0] + 12, c[1] + 3)]
        for cc, r in (((c[0] - 7, c[1]), 4.5), ((c[0], c[1] - 3), 6), ((c[0] + 7, c[1]), 4.5)):
            f.front.circle(cc, r * e, fill=mix(FILL, (90, 110, 150), 0.6), a=e)
            f.front.circle(cc, r * e, outline=f.neon((150, 170, 210)), w=0.6, a=e)
        f.front.line(cloud, f.neon((150, 170, 210)), 0.6, a=e)
        for j in range(4):
            rp = (p * 3 + j / 4.0) % 1.0
            x = c[0] - 9 + j * 6
            y = c[1] + 5 + rp * 14
            f.front.line([(x, y), (x - 0.8, y + 2.5)], f.neon((120, 200, 255)), 0.55, a=e * (1 - rp))
    return pz, props


def st_angry(p, e, i):
    shake = math.sin(TAU * p * 15) * 0.8
    hue = lerp(TUBE_HUE, 360 + 4, e) if e < 1 else 4.0
    pz = pose(eyes="angry" if e > 0.5 else "open", mouth="hiss" if e > 0.5 else "w", ear_l=-55 * e, ear_r=-55 * e,
              ear_len=lerp(1, 0.86, e), spikes=e, sq=lerp(1, 1.08, e), yoff=-2.0 * e, cx=75 + shake * e,
              tail_curl=lerp(-13, -11, e), tail_w=lerp(2.1, 3.4, e), tail_sway=3.0, tail_phase=p * 6,
              hue=hue, sat=0.9, orbit=p * 4, whisk=-1.5 * e)

    def props(f, cat):
        for s in (-1, 1):
            ph = (p * 2 + (0.5 if s > 0 else 0)) % 1.0
            base = cat.H(s * 18, -24)
            for j in range(2):
                q = (ph + j * 0.5) % 1.0
                c = (base[0] + s * q * 8, base[1] - q * 12)
                f.front.circle(c, 1.5 + 2.2 * q, outline=f.neon((255, 190, 170)), w=0.6, a=e * (1 - q))
        if pulse(p * 3 % 1.0, 0.2, 0.15) > 0:
            a = pulse(p * 3 % 1.0, 0.2, 0.15) * e
            c = cat.H(19, -14)
            for k in range(4):
                ang = math.radians(-60 + k * 40)
                f.front.line([(c[0] + 2 * math.cos(ang), c[1] + 2 * math.sin(ang)),
                              (c[0] + 5 * math.cos(ang), c[1] + 5 * math.sin(ang))], f.neon(RED), 0.8, a=a)
    return pz, props


FLICKER = [1, 1, 0.15, 1, 0.9, 0.1, 0.1, 1, 1, 1, 0.3, 1, 0.05, 0.05, 0.05, 0.6, 1, 1, 0.85, 1,
           0.2, 1, 1, 1, 0.1, 0.9, 1, 0.4, 1, 1]


def st_error(p, e, i):
    pw = FLICKER[i % 30]
    pz = pose(eyes="x", mouth="o", power=pw, tilt=-6 + 2 * math.sin(TAU * p * 6), ear_l=20, ear_r=-25,
              tail_curl=-6.0, tail_sway=9.0, tail_phase=p * 3, orbit=p, orbit_a=pw, yoff=0.5 if pw < 0.5 else 0)

    def props(f, cat):
        rng = random.Random(i)
        if pw < 0.95:
            for _ in range(3):
                c = (cat.hx + rng.uniform(-28, 28), cat.hy + rng.uniform(-28, 10))
                spark(f.front, c, rng.uniform(1.5, 3.2), YELLOW, a=0.9)
        c = (cat.hx + 33, cat.hy - 30)
        trefoil(f.front, c, 7.5, f.neon(YELLOW) if (i // 3) % 2 == 0 else ORANGE, a=1.0)
    return pz, props


def st_canceled(p, e, i):
    # 0-.36 reach; .36-.46 swat; .46-.75 smug; .75-1 mug respawns
    reach = smooth(p / 0.36)
    swat = pulse(p, 0.42, 0.06)
    smug = smooth((p - 0.48) / 0.08) * (1 - smooth((p - 0.9) / 0.1))
    pz = pose(paw_r=(4 + 10 * reach * (1 - smooth((p - 0.46) / 0.2)) + 6 * swat, -10 - 6 * reach * (1 - smooth((p - 0.46) / 0.2))),
              look=(2.5 * (1 - smug), 1.5 * (1 - smug)), eyes="closed" if smug > 0.5 else ("wide" if p < 0.46 else "open"),
              mouth="smile" if smug > 0.5 else "w", lean=3 * reach * (1 - smug), tilt=(6 * reach - 10 * smug),
              tail_sway=4.0, tail_phase=p, orbit=p, blush=0.3 * smug)

    def props(f, cat):
        table = (cat.cx + 18, 102.0)
        f.back.line([(table[0], table[1] + 1.8), (table[0] + 28, table[1] + 1.8)], f.neon(MAGENTA), 0.9)
        if p < 0.42:
            c, ang, a = (table[0] + 14, table[1] - 3.5), 0.0, 1.0
        elif p < 0.75:
            q = (p - 0.42) / 0.33
            c = (table[0] + 14 + q * 24, table[1] - 3.5 + 60 * q * q)
            ang, a = q * 300, 1.0
        else:
            q = (p - 0.75) / 0.25
            c, ang, a = (table[0] + 14, table[1] - 3.5 - (1 - smooth(q)) * 20), 0.0, smooth(q)
        mug = [(-3.6, -4), (3.6, -4), (3.0, 4), (-3.0, 4)]
        pts = [rot((c[0] + x, c[1] + y), c, ang) for x, y in mug]
        f.front.poly(pts, mix(FILL, YELLOW, 0.2), a=a)
        f.front.line(pts + [pts[0]], f.neon(YELLOW), 0.7, a=a)
        handle = [rot((c[0] + 3.6 + 2.2 * math.cos(t), c[1] + 2.2 * math.sin(t)), c, ang) for t in [(-1.4 + 2.8 * j / 8) for j in range(9)]]
        f.front.line(handle, f.neon(YELLOW), 0.6, a=a)
        if p < 0.42:
            for j in range(2):
                ph = (p * 6 + j * 0.5) % 1.0
                f.front.line([(c[0] - 1.5 + j * 3, c[1] - 5 - ph * 5), (c[0] - 0.5 + j * 3, c[1] - 7 - ph * 5)],
                             f.neon(WHITE), 0.5, a=(1 - ph) * 0.7)
        if 0.46 < p < 0.75:
            for k, (ox, oy) in enumerate(((-6, -4), (5, -7))):
                spark(f.front, (cat.hx - 26 + ox, cat.hy - 22 + oy), 2.0, f.neon(YELLOW), a=pulse(p, 0.55 + k * 0.08, 0.08))
    return pz, props


def st_tired(p, e, i):
    breath = math.sin(TAU * p)
    pz = pose(loaf=0.55, eyes="sleepy", mouth="flat", ear_l=-20, ear_r=-20, ear_len=0.95, yoff=0.6 * breath,
              tail_curl=-3.0, tail_sway=1.5, tail_phase=p, power=0.72, sat=0.7, orbit=p * 0.4, orbit_a=0.6, head_dy=2.0)

    def props(f, cat):
        sw = (cat.hx + 26, cat.hy - 14 + 2.0 * ((p * 2) % 1.0))
        drop(f.front, sw, 1.6, (130, 210, 255), a=0.9)
        b = (cat.hx - 40, cat.hy - 26)
        f.front.line([(b[0], b[1]), (b[0] + 12, b[1]), (b[0] + 12, b[1] + 6), (b[0], b[1] + 6), (b[0], b[1])], WHITE, 0.6, caps=False)
        f.front.line([(b[0] + 13.2, b[1] + 2), (b[0] + 13.2, b[1] + 4)], WHITE, 0.8, caps=False)
        if (i // 4) % 2 == 0:
            f.front.poly([(b[0] + 1.2, b[1] + 1.2), (b[0] + 3.4, b[1] + 1.2), (b[0] + 3.4, b[1] + 4.8), (b[0] + 1.2, b[1] + 4.8)], RED)
    return pz, props


def st_closed(p, e, i):
    breath = math.sin(TAU * p)
    pz = pose(loaf=1.0, eyes="closed", mouth="w", ear_l=-14, ear_r=-14, ear_len=0.92, yoff=0.7 * breath,
              sq=1.0 + 0.02 * breath, tilt=-8.0, tail_curl=-16.0, tail_sway=1.0, tail_phase=p, tail_base=-1.0,
              power=0.4, sat=0.6, orbit=0.0, orbit_a=0.3, blush=0.25)

    def props(f, cat):
        for j in range(3):
            ph = (p + j / 3.0) % 1.0
            c = (cat.hx + 24 + ph * 14, cat.hy - 14 - ph * 26)
            zzz(f.front, c, 3.0 + ph * 3.0, (150, 170, 220), a=smooth(ph * 4) * (1 - smooth((ph - 0.7) / 0.3)))
    return pz, props


STATES: Dict[str, Callable] = {
    "idle": st_idle, "listening": st_listening, "thinking": st_thinking, "typing": st_typing,
    "working": st_working, "exploring": st_exploring, "running": st_running, "delegating": st_delegating,
    "asking": st_asking, "watching": st_watching, "done": st_done, "happy": st_happy, "dance": st_dance,
    "sad": st_sad, "angry": st_angry, "error": st_error, "canceled": st_canceled, "tired": st_tired,
    "closed": st_closed,
}

# States whose whole sheet is one loop: no intro/outro blending toward NEUTRAL.
SELF_CONTAINED = {"done", "happy", "error", "canceled", "tired", "closed", "watching", "idle", "listening"}


def render_state(name: str) -> List[Image.Image]:
    n, (lo, hi), _ = SPEC[name]
    L = hi - lo + 1
    fn = STATES[name]
    frames = []
    for i in range(n):
        if i < lo:
            e = smooth((i + 1) / (lo + 1))
        elif i > hi:
            e = smooth((n - 1 - i) / (n - hi))
        else:
            e = 1.0
        p = ((i - lo) % L) / L
        target, props = fn(p, e, i)
        pz = target if name in SELF_CONTAINED else blend(target, e)
        if name == "listening":
            pz = target  # listening blends its own values
        f = Frame(pz["hue"], pz["sat"], pz["power"])
        cat = Cat(pz)
        cat.draw(f, p)
        if props:
            props(f, cat)
        frames.append(f.render())
    return frames


def save_sheet(name: str, frames: List[Image.Image], out_dir: Path) -> None:
    n, loop, ms = SPEC[name]
    rows = -(-len(frames) // COLS)
    sheet = Image.new("RGBA", (FW * COLS, FH * rows), (0, 0, 0, 0))
    for k, fr in enumerate(frames):
        sheet.paste(fr, ((k % COLS) * FW, (k // COLS) * FH))
    out_dir.mkdir(parents=True, exist_ok=True)
    webp = out_dir / f"{name}.webp"
    sheet.save(webp, "WEBP", lossless=True, method=6, exact=False)
    meta = {"w": FW, "h": FH, "cols": COLS, "durations": [ms] * n, "loop": [loop[0], loop[1]]}
    (out_dir / f"{name}.json").write_text(json.dumps(meta) + "\n")
    print(f"assets/{out_dir.name}/{name}.webp: {n} frames, loop {loop[0]}..{loop[1]}, {webp.stat().st_size // 1024} KB")


def contact_sheet(all_frames: Dict[str, List[Image.Image]], path: Path, bg: Color = (12, 14, 22)) -> None:
    names = list(all_frames)
    cols = 5
    rows = -(-len(names) // cols)
    scale = 2
    tile = (FW * scale, FH * scale)
    img = Image.new("RGB", (tile[0] * cols, (tile[1] + 14) * rows), bg)
    d = ImageDraw.Draw(img)
    for k, nm in enumerate(names):
        frs = all_frames[nm]
        lo, hi = SPEC[nm][1]
        fr = frs[(lo + hi) // 2 if nm not in ("canceled", "delegating") else lo + (hi - lo) * 2 // 3]
        x, y = (k % cols) * tile[0], (k // cols) * (tile[1] + 14)
        img.paste(fr.resize(tile, Image.NEAREST), (x, y), fr.resize(tile, Image.NEAREST))
        d.text((x + 6, y + tile[1]), nm, fill=(200, 220, 255))
    img.save(path)


def animated_preview(all_frames: Dict[str, List[Image.Image]], path: Path, bg: Color = (12, 14, 22)) -> None:
    """Every state's loop, one after another, as an animated WebP/GIF for eyeballing."""
    out: List[Image.Image] = []
    durs: List[int] = []
    for nm, frs in all_frames.items():
        _, (lo, hi), ms = SPEC[nm]
        for _ in range(2 if hi - lo < 35 else 1):
            for fr in frs[lo:hi + 1]:
                base = Image.new("RGBA", (FW * 2, FH * 2), bg + (255,))
                base.alpha_composite(fr.resize((FW * 2, FH * 2), Image.LANCZOS))
                ImageDraw.Draw(base).text((6, 4), nm, fill=(200, 220, 255))
                out.append(base.convert("RGB"))
                durs.append(ms)
    out[0].save(path, save_all=True, append_images=out[1:], duration=durs, loop=0)


def main(argv: Optional[Sequence[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Render the Atomic Neon Cat skin.")
    ap.add_argument("states", nargs="*", help="States to rebuild (default: all 19)")
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--preview", type=Path, help="Write a contact-sheet PNG here")
    ap.add_argument("--anim", type=Path, help="Write an animated preview (.gif/.webp) here")
    args = ap.parse_args(argv)
    targets = args.states or list(SPEC)
    for t in targets:
        if t not in SPEC:
            raise SystemExit(f"Unknown state: {t}")
    rendered: Dict[str, List[Image.Image]] = {}
    for name in targets:
        frames = render_state(name)
        save_sheet(name, frames, args.out)
        rendered[name] = frames
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "skin.json").write_text(json.dumps(SKIN_META, indent=2) + "\n")
    if args.preview:
        contact_sheet(rendered, args.preview)
        print(f"preview: {args.preview}")
    if args.anim:
        animated_preview(rendered, args.anim)
        print(f"animation: {args.anim}")


if __name__ == "__main__":
    sys.exit(main())
