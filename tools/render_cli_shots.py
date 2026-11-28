#!/usr/bin/env python3
"""Render the README / website CLI screenshots from atom_status.py's real output.

Draws what Antigravity CLI shows (prompt box plus Atom's status line) as a PNG,
using the exact ANSI that atom_status.render() prints for the default skin:

  assets/screenshots/cli-bar.png   one-line bar, state "done"
  assets/screenshots/cli-big.png   after `atom-toggle`: the big pixel cat, "done"

Half-block cells (▀ ▄ ▌ ▐ █) are painted as exact pixels rather than font
glyphs, so the pixel cat comes out crisp.

Usage:
  python3 tools/render_cli_shots.py [--skin neon-cat] [--out assets/screenshots]

Needs Pillow and a monospace TTF (Cascadia Mono, Consolas, DejaVu Sans Mono, ...).
Asset authoring only.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import atom_status  # noqa: E402

Color = Tuple[int, int, int]
BG: Color = (5, 26, 47)
FG: Color = (214, 222, 230)
RULE: Color = (41, 107, 120)
TEAL: Color = (2, 131, 145)
CURSOR: Color = (242, 220, 172)
PROMPT: Color = (250, 170, 80)
TOGGLE_OUT: Color = (236, 214, 160)

W = 882
PAD_X = 18
CW, CH = 9.6, 24          # terminal cell size in px
FONT_PX = 17
BAR_INFO = ("auto", "Gemini 4 Neon · high")
COLS = int((W - 2 * PAD_X) / CW)

FONT_CANDIDATES = (
    "CascadiaMono.ttf", "CascadiaCode.ttf", "consola.ttf", "DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/System/Library/Fonts/Menlo.ttc",
)


def load_font(bold: bool = False) -> ImageFont.FreeTypeFont:
    names = (("CascadiaMono.ttf",) if not bold else ()) + (("consolab.ttf",) if bold else ()) + FONT_CANDIDATES
    for n in names:
        for path in (n, f"C:/Windows/Fonts/{n}"):
            try:
                return ImageFont.truetype(path, FONT_PX)
            except OSError:
                continue
    raise SystemExit("No monospace TTF found; install DejaVu Sans Mono or Cascadia Mono.")


SGR = re.compile(r"\x1b\[([0-9;]*)m")


def parse(line: str) -> List[Tuple[str, Optional[Color], Optional[Color], bool, bool]]:
    """ANSI line -> [(char, fg, bg, bold, dim)]."""
    out = []
    fg: Optional[Color] = None
    bg: Optional[Color] = None
    bold = dim = False
    pos = 0
    for m in SGR.finditer(line + "\x1b[m"):
        for ch in line[pos:m.start()]:
            out.append((ch, fg, bg, bold, dim))
        pos = m.end()
        codes = [int(c) if c else 0 for c in m.group(1).split(";")] if m.group(1) else [0]
        k = 0
        while k < len(codes):
            c = codes[k]
            if c == 0:
                fg = bg = None
                bold = dim = False
            elif c == 1:
                bold = True
            elif c == 2:
                dim = True
            elif c in (38, 48) and k + 4 < len(codes) + 1 and codes[k + 1] == 2:
                rgb = (codes[k + 2], codes[k + 3], codes[k + 4])
                if c == 38:
                    fg = rgb
                else:
                    bg = rgb
                k += 4
            k += 1
    return out


class Term:
    def __init__(self, rows: int) -> None:
        self.h = int(rows * CH + 14)
        self.img = Image.new("RGB", (W, self.h), BG)
        self.d = ImageDraw.Draw(self.img)
        self.font = load_font()
        self.bold = load_font(bold=True)
        self.y = 4.0

    def text(self, x: float, s: str, color: Color, bold: bool = False) -> None:
        self.d.text((x, self.y + (CH - FONT_PX) / 2 - 1), s, fill=color, font=self.bold if bold else self.font)

    def ansi(self, line: str, indent: float = PAD_X) -> None:
        x = indent
        for ch, fg, bg, bold, dim in parse(line):
            fgc = fg or FG
            if dim:
                fgc = tuple(round(c * 0.62 + b * 0.38) for c, b in zip(fgc, BG))  # type: ignore[assignment]
            x0, x1 = round(x), round(x + CW)
            y0, ym, y1 = round(self.y), round(self.y + CH / 2), round(self.y + CH)
            if bg:
                self.d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=bg)
            if ch == "▀":
                self.d.rectangle((x0, y0, x1 - 1, ym - 1), fill=fgc)
            elif ch == "▄":
                self.d.rectangle((x0, ym, x1 - 1, y1 - 1), fill=fgc)
            elif ch == "█":
                self.d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=fgc)
            elif ch == "▌":
                self.d.rectangle((x0, y0, round(x + CW / 2) - 1, y1 - 1), fill=fgc)
            elif ch == "▐":
                self.d.rectangle((round(x + CW / 2), y0, x1 - 1, y1 - 1), fill=fgc)
            elif ch != " ":
                self.d.text((x, self.y + (CH - FONT_PX) / 2 - 1), ch, fill=fgc, font=self.bold if bold else self.font)
            x += CW
        self.y += CH

    def rule(self) -> None:
        y = round(self.y + CH / 2)
        self.d.line((PAD_X, y, W - 28, y), fill=RULE, width=2)
        self.y += CH

    def prompt(self) -> None:
        self.text(PAD_X, ">", PROMPT)
        self.d.rectangle((PAD_X + 22, round(self.y + 2), PAD_X + 31, round(self.y + CH - 2)), fill=CURSOR)
        self.y += CH


def shot_bar(skin: str, out: Path) -> None:
    info = {"state": "done", "mood": None, "detail": ""}
    t = Term(4)
    t.rule()
    t.prompt()
    t.rule()
    t.ansi(atom_status.render(info, COLS + atom_status.BAR_MARGIN, "bar", "truecolor", skin, BAR_INFO))
    t.img.crop((0, 0, W, 112)).save(out)  # site/index.html hard-codes 882x112


def shot_big(skin: str, out: Path) -> None:
    info = {"state": "done", "mood": None, "detail": ""}
    lines = atom_status.render(info, COLS + atom_status.BAR_MARGIN, "big", "truecolor", skin, BAR_INFO).split("\n")
    t = Term(5 + len(lines))
    t.y = 1.0
    t.d.ellipse((PAD_X, round(t.y + 7), PAD_X + 10, round(t.y + 17)), fill=TEAL)
    t.text(PAD_X + 22, "! atom-toggle", TEAL, bold=True)
    t.y += CH
    t.text(PAD_X + 28, "└", (110, 130, 150))
    t.text(PAD_X + 56, "Atom: big view", TOGGLE_OUT)
    t.y += CH
    t.rule()
    t.prompt()
    t.rule()
    t.ansi(lines[0])
    for ln in lines[1:]:
        t.ansi(ln, indent=PAD_X + 10)
    t.img.crop((0, 0, W, 318)).save(out)  # site/index.html hard-codes 882x318


def main(argv: Optional[List[str]] = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skin", default=atom_status.DEFAULT_SKIN)
    ap.add_argument("--out", type=Path, default=ROOT / "assets" / "screenshots")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    shot_bar(args.skin, args.out / "cli-bar.png")
    shot_big(args.skin, args.out / "cli-big.png")
    print(f"wrote {args.out / 'cli-bar.png'} and {args.out / 'cli-big.png'}")


if __name__ == "__main__":
    main()
