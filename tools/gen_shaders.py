"""Compile D9 page-aura GLSL variants to .qsb shader bundles.

Source of truth: ``script/backends/qt/qml/shaders/src/aura_*.glsl`` (hand-
authored GLSL 440, one themed variant per page - see ROADMAP_VISUAL.md D9).
Output (generated, do not hand-edit): ``script/backends/qt/qml/shaders/
aura_*.qsb`` consumed by ``Spectr/PageAura.qml`` through ShaderEffect.

The compiler is the ``qsb`` tool shipped inside the installed PySide6 wheel
(ShaderTools), so no separate Qt SDK install is required. Targets:
  * GLSL 100es/120 - legacy GL / software-GL RHI (offscreen CI)
  * GLSL 440       - desktop GL core profile; the app runs the OpenGL RHI
                     on Windows (the NVIDIA driver there rejects the DXBC
                     qsb emits for Qt 6.11: CreatePixelShader E_INVALIDARG,
                     which silently drops every ShaderEffect, D9 included)
  * HLSL 50        - D3D11 hosts without the GL fallback
  * MSL 12         - macOS Metal

Usage: python tools/gen_shaders.py [--check|--regen]
  --check: exit 1 if any .qsb is missing or older than its .glsl source.
  --regen: recompile even when the .qsb looks fresh.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHADERS = ROOT / "script" / "backends" / "qt" / "qml" / "shaders"
SRC_DIR = SHADERS / "src"
QSB_FLAGS = ["--glsl", "100es,120,440", "--hlsl", "50", "--msl", "12"]


def find_qsb_tool() -> Path:
    """Locate qsb(.exe) next to the installed PySide6 package."""
    spec = importlib.util.find_spec("PySide6")
    if spec is None or not spec.submodule_search_locations:
        raise RuntimeError("PySide6 is not installed - cannot compile shaders")
    pkg = Path(next(iter(spec.submodule_search_locations)))
    for name in ("qsb.exe", "qsb"):
        cand = pkg / name
        if cand.exists():
            return cand
    raise RuntimeError(f"qsb tool not found in {pkg}")


def sources() -> list[Path]:
    return sorted(SRC_DIR.glob("aura_*.glsl"))


def target(src: Path) -> Path:
    return SHADERS / (src.stem + ".qsb")


def is_stale(src: Path, out: Path) -> bool:
    if not out.exists() or out.stat().st_size == 0:
        return True
    return out.stat().st_mtime < src.stat().st_mtime


def compile_one(qsb: Path, src: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(qsb), *QSB_FLAGS, "-o", str(out), str(src)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0 or not out.exists():
        out.unlink(missing_ok=True)
        raise RuntimeError(
            f"qsb failed for {src.name}: {p.stdout}{p.stderr}")


def main(check: bool, regen: bool) -> int:
    srcs = sources()
    if not srcs:
        print("no aura_*.glsl sources found in", SRC_DIR)
        return 1
    if check:
        stale = [str(src.name) for src in srcs if is_stale(src, target(src))]
        if stale:
            print("STALE: " + ", ".join(stale))
            return 1
        print(f"{len(srcs)} aura shaders up to date")
        return 0
    qsb = find_qsb_tool()
    for src in srcs:
        out = target(src)
        if not regen and not is_stale(src, out):
            print("kept", out.relative_to(ROOT))
            continue
        compile_one(qsb, src, out)
        print("wrote", out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(check="--check" in sys.argv, regen="--regen" in sys.argv))
    except RuntimeError as e:
        print(f"[ERROR] {e}")
        sys.exit(2)
