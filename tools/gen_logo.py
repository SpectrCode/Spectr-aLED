"""Regenerate the title-bar wordmark from the master artwork (roadmap D3.1).

Source of truth: ``img/alfalogo.png`` (2170x239 RGBA master, never edited).
Output (generated, do not hand-edit):
  * script/resources/img/alfalogo.png - the logo the QML shell draws in the bar

Why a generator at all: the 38 px bar shows the wordmark at roughly 218x24 px,
i.e. minified ~10x, and Qt minifies straight-alpha bitmaps without alpha
weighting - every fully transparent texel of the master carries RGB 0,0,0, so
each mipmap step drags the thin metallic strokes toward black and the mark
arrives on the near-black band washed out (measured 46/255 mean luminance on
the bar box over #05060a). This bake

  1. bleeds the stroke colors a couple of pixels into the transparent texels
     (alpha unchanged, so nothing new is painted at full size), which keeps the
     averaging of the mip chain from darkening them, and
  2. lifts brightness/contrast of the RGB bands (alpha preserved) back up to
     ~57/255 mean, p99 227 - brighter with no clipped highlights.

Pillow + numpy only (both already in requirements).

Usage: python tools/gen_logo.py [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
MASTER = ROOT / "img" / "alfalogo.png"
OUT = ROOT / "script" / "resources" / "img" / "alfalogo.png"

BLEED_ITER = 2          # px of color bleed into transparent texels
BRIGHTNESS = 1.25       # encoded-space gain on the RGB bands
CONTRAST = 1.16         # around mid gray, restores the edge pop


def bleed(img: Image.Image, iters: int = BLEED_ITER) -> Image.Image:
    """Copy each texel's RGB into its darker-alpha neighbours (max-alpha
    dilation). Alpha is preserved, so the full-size render is unchanged; the
    mip chain just stops mixing stroke colors with black."""
    a = np.asarray(img)
    rgb, alpha = a[..., :3].copy(), a[..., 3].copy()
    for _ in range(iters):
        best_rgb, best_a = rgb.copy(), alpha.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if (dy, dx) == (0, 0):
                    continue
                src_rgb = np.roll(np.roll(rgb, dy, axis=0), dx, axis=1)
                src_a = np.roll(np.roll(alpha, dy, axis=0), dx, axis=1)
                take = src_a > best_a
                best_rgb[take] = src_rgb[take]
                best_a[take] = src_a[take]
        rgb = best_rgb
    return Image.fromarray(np.dstack([rgb, alpha]), "RGBA")


def bake(master: Image.Image) -> Image.Image:
    rgb = ImageEnhance.Brightness(bleed(master).convert("RGB")).enhance(BRIGHTNESS)
    rgb = ImageEnhance.Contrast(rgb).enhance(CONTRAST)
    out = Image.merge("RGBA", (*rgb.split(), master.getchannel("A")))
    out.info = {}                       # drop master XMP / gAMA / dpi chunks
    return out


def png_bytes(img: Image.Image) -> bytes:
    from io import BytesIO
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def main(check: bool = False) -> int:
    if not MASTER.exists():
        print(f"MASTER MISSING: {MASTER} (the wordmark master is required)")
        return 1
    blob = png_bytes(bake(Image.open(MASTER).convert("RGBA")))
    if check:
        if not OUT.exists():
            print(f"STALE: {OUT.relative_to(ROOT)} missing")
            return 1
        if OUT.read_bytes() != blob:
            print(f"STALE: {OUT.relative_to(ROOT)}")
            return 1
        print("logo asset up to date")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(blob)
    print("wrote", OUT.relative_to(ROOT), f"({len(blob)} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv))
