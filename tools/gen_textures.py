"""Generate the app texture + tray-icon assets (roadmap D1.4).

Outputs (regenerated deterministically, do not hand-edit):
  * script/resources/textures/grain-dark.png   - 256x256 RGBA alpha noise (2%)
  * script/resources/textures/grain-light.png  - stronger grain for light bg
  * script/resources/textures/mesh-dark.png    - 512x512 mesh gradient (blurred
    radial blobs from Theme.backdrop.meshDark)
  * script/resources/textures/mesh-light.png   - light-scheme variant
  * script/resources/icons/app/tray-16.png     - tray glyph (LED dot row, accent)
  * script/resources/icons/app/tray-32.png
  * script/resources/icons/app/spectr-tray.ico - 16 + 32 packed

Pillow + numpy only (both already in requirements). Colors are sampled from
script/resources/theme.json so the single token source stays authoritative.

Usage: python tools/gen_textures.py [--check]
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "script"
THEME = SCRIPT / "resources" / "theme.json"
TEX_DIR = SCRIPT / "resources" / "textures"
APP_ICON_DIR = SCRIPT / "resources" / "icons" / "app"


def load_cfg() -> dict:
    return json.loads(THEME.read_text(encoding="utf-8"))


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def grain(alpha_pct: int) -> Image.Image:
    rng = np.random.default_rng(1234)   # deterministic
    a = (rng.random((256, 256)) * 255).astype(np.uint8)
    alpha = (np.clip(a * 0, 0, 0) + round(255 * alpha_pct / 100)).astype(np.uint8)
    rgba = np.dstack([np.full((256, 256), 255, np.uint8),
                      np.full((256, 256), 255, np.uint8),
                      np.full((256, 256), 255, np.uint8),
                      np.where(a > 128, alpha, 0).astype(np.uint8)])
    return Image.fromarray(rgba, "RGBA")


def mesh(colors: list[str], size: int = 512) -> Image.Image:
    """Additive blurred radial blobs on the darkest bg color."""
    base = np.array(_hex(colors[-1]), float)
    acc = np.tile(base, (size, size, 1))
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    # three blobs at fixed off-center anchors, radius ~ half canvas
    anchors = [(0.28, 0.22), (0.72, 0.34), (0.46, 0.78)]
    for (fx, fy), col in zip(anchors, colors):
        col_np = np.array(_hex(col), float)
        d2 = ((xx - fx * size) ** 2 + (yy - fy * size) ** 2) / (size * 0.52) ** 2
        w = np.exp(-d2 * 2.2)[..., None]
        acc = acc * (1 - w * 0.85) + col_np * w * 0.85 + (acc - base) * 0.0
    # second softer pass widens the blend edges
    img = Image.fromarray(np.clip(acc, 0, 255).astype(np.uint8), "RGB")
    return img


def tray_icon(size: int, accent_rgb: tuple[int, int, int],
              bg_rgb: tuple[int, int, int]) -> Image.Image:
    im = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size * 4
    pad = int(s * 0.18)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=int(s * 0.22),
                        fill=bg_rgb, outline=accent_rgb, width=max(2, s // 22))
    row_y = int(s * 0.5)
    r = int(s * 0.075)
    gap = (s - 2 * pad) / 4.0
    tints = [accent_rgb,
             tuple(min(255, c + 60) for c in accent_rgb),
             tuple(int(c * 0.6) for c in accent_rgb)]
    for i in range(1, 4):
        cx = pad + gap * i
        col = tints[i % len(tints)]
        d.ellipse([cx - r, row_y - r, cx + r, row_y + r], fill=col)
    d.line([pad, row_y, s - pad, row_y], fill=(255, 255, 255, 40),
           width=max(1, s // 40))
    return im.resize((size, size), Image.LANCZOS)


def png_bytes(img: Image.Image) -> bytes:
    from io import BytesIO
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def targets() -> dict[Path, object]:
    """Path -> (Pillow image | raw bytes) pairs for PNG/ICO write-out."""
    cfg = load_cfg()
    bd = cfg["backdrop"]
    accent = _hex(cfg["color"]["accent"]["dark"])
    bg = _hex(cfg["color"]["bg"]["dark"])
    t16 = tray_icon(16, accent, bg)
    t32 = tray_icon(32, accent, bg)
    return {
        TEX_DIR / "grain-dark.png": grain(bd["grainAlphaDark"]),
        TEX_DIR / "grain-light.png": grain(bd["grainAlphaLight"]),
        TEX_DIR / "mesh-dark.png": mesh(list(bd["meshDark"])),
        TEX_DIR / "mesh-light.png": mesh(list(bd["meshLight"])),
        APP_ICON_DIR / "tray-16.png": t16,
        APP_ICON_DIR / "tray-32.png": t32,
        APP_ICON_DIR / "spectr-tray.ico": ico_bytes(t16, t32),
    }


def ico_bytes(img16: Image.Image, img32: Image.Image) -> bytes:
    """Pack two PNG-compressed ICO entries (ICONDIRENTRY + PNG payload)."""
    from io import BytesIO
    imgs = [img16, img32]
    blobs = [png_bytes(im) for im in imgs]
    header = 6 + 16 * len(imgs)
    out = BytesIO()
    out.write(b"\x00\x00\x01\x00" + len(imgs).to_bytes(2, "little"))
    offs = [header + sum(len(b) for b in blobs[:i]) for i in range(len(imgs))]
    for img, blob, off in zip(imgs, blobs, offs):
        d = max(1, min(256, max(img.size)))
        dim = b"\x00" if d >= 256 else bytes([d])
        out.write(dim + dim + b"\x00\x00\x01\x00\x20\x00")
        out.write(len(blob).to_bytes(4, "little"))
        out.write(off.to_bytes(4, "little"))
    for blob in blobs:
        out.write(blob)
    return out.getvalue()


def main(check: bool = False) -> int:
    targets_map = targets()
    want: dict[Path, bytes] = {}
    for p, obj in targets_map.items():
        want[p] = obj if isinstance(obj, bytes) else png_bytes(obj)
    stale, missing = [], []
    for p, blob in want.items():
        if not p.exists():
            missing.append(str(p.relative_to(ROOT)))
        elif p.read_bytes() != blob:
            stale.append(str(p.relative_to(ROOT)))
    if check:
        bad = missing + stale
        print(f"textures ok ({len(want)})" if not bad else f"STALE TEXTURES: {bad}")
        return 1 if bad else 0
    for p, blob in want.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
        print("wrote", p.relative_to(ROOT), f"({len(blob)} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv))
