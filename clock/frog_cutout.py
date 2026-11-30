"""Cut the three hand-drawn frogs out of the drawing into transparent PNGs.

    python clock/frog_cutout.py <drawing.png>

The drawing is three frogs side by side on white. The white that touches the edge of
each frog's box becomes transparent; white inside the outline (the throat stripes, the
belly) stays. Each cut-out is saved at half the drawing's size in assets/frogs/, plus a
quarter-size <name>-small.png that the floor tiles embed.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "assets" / "frogs"
NAMES = ("brown", "green", "tan")          # left to right in the drawing
PAD = 6


def frogs(im: Image.Image):
    a = np.asarray(im.convert("RGB")).astype(int)
    ink = a.min(axis=2) < 225
    cols = np.where(ink.any(axis=0))[0]
    groups, start = [], cols[0]
    for c0, c1 in zip(cols, cols[1:]):
        if c1 - c0 > 20:
            groups.append((start, c0)); start = c1
    groups.append((start, cols[-1]))
    for x0, x1 in groups:
        rows = np.where(ink[:, x0:x1 + 1].any(axis=1))[0]
        yield x0 - PAD, rows[0] - PAD, x1 + PAD + 1, rows[-1] + PAD + 1


def cut(im: Image.Image, box) -> Image.Image:
    rgb = im.convert("RGB").crop(box)
    a = np.asarray(rgb).astype(int)
    light = Image.fromarray(((a.min(axis=2) > 236) * 255).astype("uint8")).copy()   # own buffer, so the fill sticks
    # flood the light pixels that touch the border: that's the background
    w, h = light.size
    for seed in [(x, 0) for x in range(0, w, 8)] + [(x, h - 1) for x in range(0, w, 8)] + \
                [(0, y) for y in range(0, h, 8)] + [(w - 1, y) for y in range(0, h, 8)]:
        if light.getpixel(seed) == 255:
            ImageDraw.floodfill(light, seed, 128)
    bg = np.asarray(light) == 128
    alpha = Image.fromarray(((~bg) * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(.7))
    out = rgb.copy(); out.putalpha(alpha)
    return out


def main(src: str) -> None:
    im = Image.open(src)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, box in zip(NAMES, frogs(im)):
        frog = cut(im, box)
        frog = frog.resize((frog.width // 2, frog.height // 2), Image.LANCZOS)
        frog.save(OUT / f"{name}.png", optimize=True)
        # the copy embedded in the floor tiles: half again, still ~2x on a retina screen
        frog.resize((round(frog.width * .5), round(frog.height * .5)), Image.LANCZOS).save(
            OUT / f"{name}-small.png", optimize=True)
        print(name, box, frog.size)


if __name__ == "__main__":
    main(sys.argv[1])
