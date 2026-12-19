#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1"]
# ///
"""Build the LEAF brand SVGs in this folder.

Text is drawn as outlines from Space Grotesk (SIL Open Font License), so the
logos render without the font installed. The font comes from the npm package
@fontsource-variable/space-grotesk, pinned to one version and checked against
its published hash; it is downloaded once into a cache folder.

Usage:
    uv run assets/brand/build_logos.py           # rewrite the SVGs
    uv run assets/brand/build_logos.py --check   # fail if an SVG is out of date

Without uv, install fonttools and brotli, then run it with python3.
"""

import argparse
import base64
import hashlib
import io
import os
import sys
import tarfile
import urllib.request
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

TAGLINE = ("Libre", "Extensible", "Agentic", "Factory")

FONT_URL = "https://registry.npmjs.org/@fontsource-variable/space-grotesk/-/space-grotesk-5.3.1.tgz"
FONT_SHA512 = "GhwnT6YFaclGwj/9pICM7l1TIXxlV1SH4m2hc0dFkkrmonervA/Hl88sMblYVYMFxfDVLaUQ7Hr4xw8lqM4+Dg=="
FONT_MEMBER = "package/files/space-grotesk-latin-wght-normal.woff2"

LIGHT = {"leaf": "#1F4D3A", "background": "#F6F4EE", "node": "#E8833A",
         "wordmark": "#1F4D3A", "initials": "#B4521A", "tagline": "#3D4A43"}
DARK = {"leaf": "#4FB37A", "background": "#12291F", "node": "#F0904A",
        "wordmark": "#F6F4EE", "initials": "#F0904A", "tagline": "#B9CBBF"}

# Type settings: (size in px, weight, letter-spacing in em).
WORDMARK = {"horizontal": (168, 700, -0.03), "stacked": (96, 700, -0.03)}
TAG = {"horizontal": (22, 500, 0.16), "stacked": (13, 500, 0.12)}
SEPARATOR = " \u00b7 "


def load_font(cache_dir: Path) -> TTFont:
    archive = cache_dir / FONT_URL.rsplit("/", 1)[1]
    if not archive.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(FONT_URL) as response:
            archive.write_bytes(response.read())
    data = archive.read_bytes()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != FONT_SHA512:
        sys.exit(f"{archive}: hash mismatch, delete it and run again")
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        return TTFont(io.BytesIO(tar.extractfile(FONT_MEMBER).read()))


def draw_text(font: TTFont, runs, size, weight, tracking):
    """Draw each run as one SVG path, set on a shared baseline.

    Returns the path data of each run and the width of the whole text."""
    glyphs = font.getGlyphSet(location={"wght": weight})
    cmap = font.getBestCmap()
    scale = size / font["head"].unitsPerEm
    x = 0
    paths = []
    for run in runs:
        pen = SVGPathPen(glyphs)
        for char in run:
            glyph = glyphs[cmap[ord(char)]]
            glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, x, 0)))
            x += round(glyph.width) * scale + tracking * size
        paths.append(pen.getCommands())
    return paths, x - tracking * size


def tagline_runs():
    """Split the tagline into alternating runs: initial, rest of the word."""
    runs = []
    for i, word in enumerate(TAGLINE):
        word = word.upper()
        runs += [word[0], word[1:] + (SEPARATOR if i < len(TAGLINE) - 1 else "")]
    return runs


def leaf(c, fill=None, veins=None):
    """The leaf mark on a 120 x 120 grid; its veins form a branching node graph."""
    fill = fill or c["leaf"]
    veins = veins or c["background"]
    nodes = "".join(f'<circle cx="{x}" cy="{y}" r="5.5" fill="{c["node"]}"/>'
                    for x, y in ((80, 76), (39, 56), (78, 40)))
    return (f'<path d="M60 6 C 98 28, 104 76, 60 112 C 16 76, 22 28, 60 6 Z" fill="{fill}"/>'
            f'<path d="M60 112 L60 24" stroke="{veins}" stroke-width="4" stroke-linecap="round"/>'
            f'<path d="M60 92 L80 76 M60 72 L39 56 M60 54 L78 40" stroke="{veins}" '
            f'stroke-width="3.5" stroke-linecap="round" fill="none"/>{nodes}'
            f'<path d="M60 112 L60 118" stroke="{fill}" stroke-width="4" stroke-linecap="round"/>')


def svg(width, height, label, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{round(width)}" height="{round(height)}" '
            f'viewBox="0 0 {width:.2f} {height:.2f}" role="img" aria-label="{label}">'
            f'<title>{label}</title>{body}</svg>\n')


def logo(font, c, layout):
    word_size, word_weight, word_tracking = WORDMARK[layout]
    (word,), word_width = draw_text(font, ["LEAF"], word_size, word_weight, word_tracking)
    tag, tag_width = draw_text(font, tagline_runs(), *TAG[layout])
    if layout == "horizontal":
        # Leaf 200 px tall on the left; text starts 48 px after it.
        width, height = round(248 + max(word_width, tag_width), 2), 200.0
        leaf_at = "translate(0 0.0) scale(1.66667)"
        word_at, tag_at = "translate(248 137.1)", "translate(248 180.5)"
    else:
        # Leaf 170 px wide above the wordmark, all centred.
        width, height = round(max(170, word_width, tag_width), 2), 288.3
        leaf_at = f"translate({(width - 170) / 2} 0) scale(1.41667)"
        word_at = f"translate({(width - word_width) / 2} 257.2)"
        tag_at = f"translate({(width - tag_width) / 2} 286.3)"
    tag_paths = "".join(f'<path fill="{c["initials"] if i % 2 == 0 else c["tagline"]}" d="{d}"/>'
                        for i, d in enumerate(tag))
    body = (f'<g transform="{leaf_at}">{leaf(c)}</g>'
            f'<g transform="{word_at}"><path fill="{c["wordmark"]}" d="{word}"/></g>'
            f'<g transform="{tag_at}">{tag_paths}</g>')
    return svg(width, height, "LEAF \u2014 " + " ".join(TAGLINE), body)


def mark(c):
    return svg(120, 120, "LEAF", f'<g transform="translate(0 0) scale(1.00000)">{leaf(c)}</g>')


def icon():
    c = LIGHT
    background = f'<rect x="0" y="0" width="400" height="400" rx="92" fill="{c["leaf"]}"/>'
    body = leaf(c, fill=c["background"], veins=c["leaf"])
    return svg(400, 400, "LEAF", f'{background}<g transform="translate(70 70) scale(2.16667)">{body}</g>')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if an SVG is out of date, change nothing")
    parser.add_argument("--cache", type=Path, help="folder for the downloaded font package",
                        default=Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "leaf-brand")
    args = parser.parse_args()

    font = load_font(args.cache)
    files = {
        "leaf-logo.svg": logo(font, LIGHT, "horizontal"),
        "leaf-logo-dark.svg": logo(font, DARK, "horizontal"),
        "leaf-logo-stacked.svg": logo(font, LIGHT, "stacked"),
        "leaf-logo-stacked-dark.svg": logo(font, DARK, "stacked"),
        "leaf-mark.svg": mark(LIGHT),
        "leaf-mark-dark.svg": mark(DARK),
        "leaf-icon.svg": icon(),
    }
    here = Path(__file__).resolve().parent
    stale = [name for name, content in files.items()
             if not (here / name).exists() or (here / name).read_text() != content]
    if args.check:
        for name in stale:
            print(f"out of date: {name}")
        sys.exit(1 if stale else 0)
    for name in stale:
        (here / name).write_text(files[name])
        print(f"wrote {name}")
    if not stale:
        print("all SVGs up to date")


if __name__ == "__main__":
    main()
