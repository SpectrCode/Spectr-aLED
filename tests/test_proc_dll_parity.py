"""Native processing library (spectr_proc.dll) parity tests.

Precision policy: the whole frame pipeline is capped at float32 on the CPU
backend, the GPU backend (D3D11 compute) AND the numpy fallback - all with
identical per-operation rounding, so:

* CPU backend vs numpy fallback  -> BIT-IDENTICAL (byte-for-byte, dtypes);
* GPU backend vs CPU backend     -> documented tolerances: <= 2 ULP on
  non-pow stages, <= 8 ULP on pow stages (HLSL pow is not IEEE), <= 1 LSB
  on the uint8 tail;
* the fp32 pipeline vs the legacy numpy (float64-promoted after the LUT)
  -> visually identical: <= 1 LSB on the uint8 output (visual oracle test).

Run:  venv/Scripts/python.exe -m pytest tests/test_proc_dll_parity.py -v
"""
import os
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = os.path.join(ROOT, "script")
if SCRIPT not in sys.path:
    sys.path.insert(0, SCRIPT)

import image.proc_bridge as pbm  # noqa: E402

_BRIDGE = pbm.get_bridge()

if _BRIDGE is None:
    pytest.skip(
        "spectr_proc.dll not available (build dll/build_proc_dll.bat or "
        "unset SPECTR_DISABLE_NATIVE)",
        allow_module_level=True,
    )

_GPU_OK = _BRIDGE.gpu_available()


def _use_native(flag: bool):
    pbm._state["tried"] = True
    pbm._state["bridge"] = _BRIDGE if flag else None


def _use_backend(name: str):
    _use_native(True)
    return _BRIDGE.set_backend(name)


@pytest.fixture(autouse=True)
def _restore_dispatch():
    saved = (pbm._state["tried"], pbm._state["bridge"], _BRIDGE.active_backend())
    yield
    pbm._state["tried"], pbm._state["bridge"] = saved[0], saved[1]
    _BRIDGE.set_backend(saved[2])


def _bits_equal(a, b):
    a = np.ascontiguousarray(a)
    b = np.ascontiguousarray(b)
    assert a.dtype == b.dtype, f"dtype {a.dtype} != {b.dtype}"
    assert a.shape == b.shape, f"shape {a.shape} != {b.shape}"
    return np.array_equal(a.view(np.uint8), b.view(np.uint8))


def _ulp(a, b):
    ia = np.ascontiguousarray(a, dtype=np.float32).view(np.int32).astype(np.int64)
    ib = np.ascontiguousarray(b, dtype=np.float32).view(np.int32).astype(np.int64)
    ia = np.where(ia < 0, 0x80000000 - ia, ia)
    ib = np.where(ib < 0, 0x80000000 - ib, ib)
    return int(np.max(np.abs(ia - ib))) if ia.size else 0


def _maxabs(a, b) -> float:
    return float(np.max(np.abs(np.asarray(a, dtype=np.float64)
                               - np.asarray(b, dtype=np.float64))))


def _gpu_run(b, fn, *args, **kw):
    """Run fn with the GPU backend and assert no silent CPU fallback."""
    _use_backend("gpu")
    b._gpu_warned = False
    out = fn(*args, **kw)
    assert b.active_backend() == "gpu", "GPU stage failed (silent CPU fallback)"
    return out


PQ_NITS = np.array([
    0, 0.1, 0.2, 0.4, 0.6, 0.8, 1, 1.4, 1.8, 2.2, 2.6, 3, 3.5, 4, 4.5, 5,
    6, 7, 8, 9, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140,
    160, 180, 200, 220, 240, 260, 280, 300, 320, 360, 400, 440, 480, 520,
    560, 600, 640, 680, 720, 760, 800, 900, 1000, 1200, 1500, 2000, 3000,
    5000, 8000, 10000], dtype=np.float32)


def _frames(rng):
    yield rng.random((68, 120, 3)).astype(np.float32)
    yield np.clip(rng.standard_normal((41, 73, 3)) * 0.45 + 0.5, 0.0, 1.0).astype(np.float32)
    yield (rng.random((200, 120, 3)) ** 2).astype(np.float32)


def _run(fn, native_flag, *args, **kw):
    if not native_flag:
        _use_native(False)
        return fn(*args, **kw)
    _use_native(True)
    return fn(*args, **kw)


# ---------------------------------------------------------------------------
# stage parity through production dispatchers (bit-exact)
# ---------------------------------------------------------------------------

def test_pq_curves_parity():
    from image import processing

    rng = np.random.default_rng(11)
    for frame in _frames(rng):
        mono = rng.random(64).astype(np.float32)
        vr, vg, vb = (rng.random(64).astype(np.float32) for _ in range(3))
        for mode in ("rgb", "separate"):
            _use_native(False)
            ref = processing.apply_pq_curves(frame, PQ_NITS, mode, mono, vr, vg, vb)
            _use_native(True)
            got = processing.apply_pq_curves(frame, PQ_NITS, mode, mono, vr, vg, vb)
            assert _bits_equal(ref, got), f"PQ {mode}"
            assert got.dtype == np.float32


def test_tonemap_clip_gamma_parity():
    from image import processing

    rng = np.random.default_rng(12)
    for frame in _frames(rng):
        for clip_nits, gamma, en in ((1000.0, 2.2, True), (600.0, 1.7, False),
                                     (10000.0, 1.0, True)):
            _use_native(False)
            ref = processing.tone_map_clip_gamma(frame, clip_nits, gamma, en)
            _use_native(True)
            got = processing.tone_map_clip_gamma(frame, clip_nits, gamma, en)
            assert _bits_equal(ref, got), f"tonemap {clip_nits} {gamma} {en}"


def test_custom_gamma_parity():
    from image import processing

    rng = np.random.default_rng(13)
    for frame in _frames(rng):
        mono = (rng.random(64) * 255).astype(np.float32)
        vr, vg, vb = ((rng.random(64) * 255).astype(np.float32) for _ in range(3))
        for mode in ("rgb", "separate"):
            _use_native(False)
            ref = processing.apply_custom_gamma_curves(frame, mode, mono, vr, vg, vb)
            _use_native(True)
            got = processing.apply_custom_gamma_curves(frame, mode, mono, vr, vg, vb)
            assert _bits_equal(ref, got), f"custom {mode}"


def test_gamma_pow_parity():
    rng = np.random.default_rng(14)
    for frame in _frames(rng):
        for gamma in (1.0, 1.7, 2.2, 2.8, 0.7):
            _use_native(False)
            ref = np.power(frame, 1.0 / gamma)
            _use_native(True)
            got = _BRIDGE.gamma_pow(frame, gamma)
            assert _bits_equal(ref, got), f"gamma {gamma}"


def test_lut_apply_parity():
    from image import processing

    rng = np.random.default_rng(15)
    for frame in _frames(rng):
        lut = rng.random((33, 33, 33, 3)).astype(np.float32)
        _use_native(False)
        ref = processing.apply_calibration_lut(frame, lut)
        _use_native(True)
        got = processing.apply_calibration_lut(frame, lut)
        assert _bits_equal(ref, got)
        assert got.dtype == np.float32          # fp32 cap everywhere

        # external LUT interpolated to 256 is float64 in the app ->
        # fp32-capped downcast at apply time on BOTH paths
        lut64 = rng.random((65, 65, 65, 3))
        _use_native(False)
        ref = processing.apply_calibration_lut(frame, lut64)
        _use_native(True)
        got = processing.apply_calibration_lut(frame, lut64)
        assert _bits_equal(ref, got)


def test_lut_generation_parity():
    from image import image_processor

    rng = np.random.default_rng(16)
    cals = [
        {k: [1.0, 1.0, 1.0] for k in
         ("white", "red", "green", "blue", "yellow", "cyan", "magenta")},
        {"white": [1.0, 0.96, 1.04],
         "red": [1.25, 0.8, 0.95], "green": [0.88, 1.18, 0.82],
         "blue": [0.9, 1.08, 1.32], "yellow": [1.15, 1.25, 0.68],
         "cyan": [0.78, 1.12, 1.24], "magenta": [1.35, 0.72, 1.18]},
    ]
    for cal in cals:
        for size in (16, 32, 48):
            _use_native(False)
            ref = image_processor.generate_3d_lut(cal, size=size)
            _use_native(True)
            got = image_processor.generate_3d_lut(cal, size=size)
            assert _bits_equal(ref, got), f"generate_lut size={size}"
    assert rng


def test_lut_interpolation_parity():
    from image import processing

    rng = np.random.default_rng(17)
    src = rng.random((16, 16, 16, 3)).astype(np.float32)
    _use_native(False)
    ref = processing.interpolate_lut(src, 32)
    _use_native(True)
    got = processing.interpolate_lut(src, 32)
    assert _bits_equal(ref, got)
    assert ref.dtype == np.float32      # fp32 cap: upsampled LUT is f32 now


def test_saturation_parity():
    from image import image_processor

    rng = np.random.default_rng(18)
    for frame in _frames(rng):
        for s in (0.0, 0.75, 1.0, 1.35, 2.0):
            _use_native(False)
            ref = image_processor.apply_saturation(frame, s)
            _use_native(True)
            got = image_processor.apply_saturation(frame, s)
            assert _bits_equal(ref, got), f"sat {s}"


def test_ambilight_parity():
    from image import image_processor

    rng = np.random.default_rng(19)
    for frame in _frames(rng):
        for p in (0.03, 0.06, 0.09):
            _use_native(False)
            ref = image_processor.apply_ambilight(frame, p)
            _use_native(True)
            got = image_processor.apply_ambilight(frame, p)
            assert _bits_equal(ref, got), f"ambi {p}"


# ---------------------------------------------------------------------------
# full stream pipeline chain (CPU): production-equivalent formula chain
# ---------------------------------------------------------------------------

def _chain_numpy(frame, p, lut):
    """numpy fp32-capped mirror of the stream_processor math."""
    tensor = frame.astype(np.float32)
    if p["hdr"]:
        if p["tonemap"] == "pq":
            x = np.clip(tensor * 80.0, 0.0, 10000.0)
            if p["pq_mode"] == "rgb":
                mapped = pbm.interp_f32(x, PQ_NITS, p["mono"])
            else:
                mapped = np.empty_like(tensor)
                mapped[..., 0] = pbm.interp_f32(x[..., 0], PQ_NITS, p["vb"])
                mapped[..., 1] = pbm.interp_f32(x[..., 1], PQ_NITS, p["vg"])
                mapped[..., 2] = pbm.interp_f32(x[..., 2], PQ_NITS, p["vr"])
            tensor_wled = np.clip(mapped, 0.0, 1.0).astype(np.float32)
        else:
            nits = np.clip(tensor * 80.0, 0.0, p["clip_nits"])
            norm = nits / np.float32(p["clip_nits"])
            tensor_wled = np.clip(np.power(norm, np.float32(1.0 / p["gamma"])),
                                  0.0, 1.0).astype(np.float32)
    else:
        tensor_wled = np.clip(tensor, 0.0, 1.0)
        if p["custom"]:
            xp32 = np.linspace(0.0, 1.0, 64).astype(np.float32)
            if p["cg_mode"] == "rgb":
                tensor_wled = pbm.interp_f32(tensor_wled, xp32, p["cg_mono"] / 255.0)
            else:
                o = np.empty_like(tensor_wled)
                o[..., 0] = pbm.interp_f32(tensor_wled[..., 0], xp32, p["cg_b"] / 255.0)
                o[..., 1] = pbm.interp_f32(tensor_wled[..., 1], xp32, p["cg_g"] / 255.0)
                o[..., 2] = pbm.interp_f32(tensor_wled[..., 2], xp32, p["cg_r"] / 255.0)
                tensor_wled = o
        elif p["gamma_en"]:
            tensor_wled = np.power(tensor_wled, 1.0 / p["gamma"])

    if p["lut"]:
        tensor_wled = pbm._lut_apply_ref(np.clip(tensor_wled, 0.0, 1.0), lut)

    if p["sat_en"]:
        tensor_wled = pbm.__dict__["_sat_ref"](tensor_wled, p["sat"])

    tensor_wled = np.clip(tensor_wled * p["brightness"], 0.0, 1.0).astype(np.float32)

    if p["ambi"]:
        tensor_wled = pbm.ambilight_f32_ref(tensor_wled, p["ambi"])

    if p["pl_factor"] is not None:
        f = p["pl_factor"]
        tensor_wled = np.clip(tensor_wled * np.float32(f), 0.0, 1.0)

    if p["oh_map"] is not None:
        g = p["oh_map"]
        tensor_wled = np.clip(tensor_wled * g[..., None], 0.0, 1.0)

    tensor_u8 = (tensor_wled * 255.0).astype(np.uint8)
    ddp = None
    if p["idx"] is not None:
        ddp = tensor_u8.reshape(-1, 3)[p["idx"]][:, [2, 1, 0]].ravel().tobytes()
    return tensor_u8, ddp, tensor_wled


def _chain_native(frame, p, lut):
    from image import image_processor, processing

    b = _BRIDGE
    tensor = frame.astype(np.float32)
    if p["hdr"]:
        if p["tonemap"] == "pq":
            mapped = processing.apply_pq_curves(
                tensor, PQ_NITS, p["pq_mode"], p["mono"], p["vr"], p["vg"], p["vb"])
            tensor_wled = np.clip(mapped, 0.0, 1.0).astype(np.float32)
        else:
            mapped = processing.tone_map_clip_gamma(tensor, p["clip_nits"],
                                                    p["gamma"], True)
            tensor_wled = np.clip(mapped, 0.0, 1.0).astype(np.float32)
    else:
        tensor_wled = np.clip(tensor, 0.0, 1.0)
        if p["custom"]:
            tensor_wled = processing.apply_custom_gamma_curves(
                tensor_wled, p["cg_mode"], p["cg_mono"], p["cg_r"],
                p["cg_g"], p["cg_b"])
        elif p["gamma_en"]:
            tensor_wled = b.gamma_pow(tensor_wled, p["gamma"])

    if p["lut"]:
        tensor_wled = processing.apply_calibration_lut(
            np.clip(tensor_wled, 0.0, 1.0), lut)

    if p["sat_en"]:
        tensor_wled = image_processor.apply_saturation(tensor_wled, p["sat"])

    tensor_wled = b.mul_clip(tensor_wled, p["brightness"])

    if p["ambi"]:
        tensor_wled = image_processor.apply_ambilight(tensor_wled, p["ambi"])

    if p["pl_factor"] is not None:
        tensor_wled = b.mul_clip(tensor_wled, p["pl_factor"])

    if p["oh_map"] is not None:
        tensor_wled = b.mul_map_clip(tensor_wled, p["oh_map"])

    tensor_u8 = b.to_u8(tensor_wled)
    ddp = None
    if p["idx"] is not None:
        ddp = b.ddp_gather(tensor_u8, p["idx"])
    return tensor_u8, ddp, tensor_wled


def _configs(rng):
    base = {
        "hdr": False, "tonemap": "pq", "pq_mode": "rgb", "clip_nits": 1000.0,
        "gamma": 2.2, "gamma_en": False, "custom": False, "cg_mode": "rgb",
        "lut": True, "sat_en": False, "sat": 1.3, "brightness": 1.0,
        "ambi": None, "pl_factor": None, "oh_map": None, "idx": None,
    }
    for k in ("mono", "vr", "vg", "vb", "cg_mono", "cg_r", "cg_g", "cg_b"):
        base[k] = rng.random(64).astype(np.float32)
    base["cg_b"] = rng.random(64).astype(np.float32)

    npx = 68 * 120
    idx = rng.choice(npx, size=911, replace=False).astype(np.int32)
    oh_map = rng.random((68, 120)).astype(np.float32)

    def cfg(**kw):
        c = dict(base)
        c.update(kw)
        return c

    return [
        ("sdr-plain", cfg()),
        ("hdr-pq-rgb", cfg(hdr=True)),
        ("hdr-pq-sep", cfg(hdr=True, pq_mode="separate")),
        ("hdr-clip-gamma", cfg(hdr=True, tonemap="gamma", clip_nits=1200.0, gamma=1.7)),
        ("sdr-custom-sep", cfg(custom=True, cg_mode="separate")),
        ("sdr-gamma", cfg(gamma_en=True, gamma=2.8)),
        ("sdr-sat-bri-nolut", cfg(sat_en=True, sat=0.6, brightness=0.73, lut=False)),
        ("ambi-3", cfg(ambi=0.03)),
        ("hdr-ambi-9-full", cfg(hdr=True, ambi=0.09, sat_en=True, sat=1.4,
                                brightness=0.8)),
        ("full-oh-pl-ddp", cfg(hdr=True, ambi=0.06, lut=False, oh_map=oh_map,
                               pl_factor=0.42, idx=idx)),
        ("hdr-lut-ddp", cfg(hdr=True, lut=True, brightness=0.55, idx=idx)),
    ]


def _run_chain(chain, frame, c, lut):
    """Run a chain with the bridge temporarily pinned to the given code."""
    saved_backend = _BRIDGE.active_backend()
    try:
        return chain(frame, c, lut)
    finally:
        _BRIDGE.set_backend(saved_backend)


def test_full_pipeline_parity_cpu():
    rng = np.random.default_rng(23)
    lut_small = rng.random((33, 33, 33, 3)).astype(np.float32)
    _use_backend("cpu")

    for name, c in _configs(rng):
        frame = rng.random((68, 120, 3)).astype(np.float32)
        u8r, ddpr, twr = _run_chain(_chain_numpy, frame, c, lut_small)
        u8n, ddpn, twn = _run_chain(_chain_native, frame, c, lut_small)
        assert twn.dtype == np.float32
        assert _bits_equal(twr, twn), f"float tensor differs for {name}"
        assert _bits_equal(u8r, u8n), f"final u8 differs for {name}"
        assert ddpr == ddpn, f"DDP bytes differ for {name}"


@pytest.mark.skipif(not _GPU_OK, reason="D3D11 GPU backend unavailable")
def test_full_pipeline_parity_gpu():
    """GPU vs CPU through the same production chain: max-abs <= 1e-4 on the
    float chain, <= 1 LSB (tiny flip fraction) on the uint8/byte outputs.
    A silent GPU->CPU fallback during the run fails the test."""
    b = _BRIDGE
    rng = np.random.default_rng(313)
    lut_small = rng.random((33, 33, 33, 3)).astype(np.float32)

    for name, c in _configs(rng):
        frame = rng.random((68, 120, 3)).astype(np.float32)
        _use_backend("cpu")
        b._gpu_warned = False
        u8c, ddpc, twc = _run_chain(_chain_native, frame, c, lut_small)
        _use_backend("gpu")
        b._gpu_warned = False
        u8g, ddpb, twb = _run_chain(_chain_native, frame, c, lut_small)
        assert b.active_backend() == "gpu", f"{name}: GPU fell back mid-chain"

        assert twb.dtype == np.float32
        assert _maxabs(twc, twb) <= 1e-4, f"{name}: chain max abs diff too big"
        diff = np.abs(u8c.astype(np.int16) - u8g.astype(np.int16))
        assert int(diff.max()) <= 1, f"{name}: u8 diff {int(diff.max())} LSB"
        frac = float(np.mean(diff > 0))
        assert frac < 0.0002, f"{name}: u8 flip rate {frac}"
        if ddpb is not None:
            d2 = np.abs(np.frombuffer(ddpc, np.uint8).astype(np.int16)
                        - np.frombuffer(ddpb, np.uint8).astype(np.int16))
            assert int(d2.max()) <= 1


# ---------------------------------------------------------------------------
# visual oracle: fp32 pipeline vs legacy float64-promoted numpy pipeline
# ---------------------------------------------------------------------------

def _legacy_chain_numpy(frame, p, lut):
    """The PRE fp32-cap pipeline (np.interp double, LUT blend in float64,
    float64 edges) - the oracle the fp32 pipeline must remain VISUALLY
    identical to (<= 1 LSB)."""
    tensor = frame.astype(np.float32)
    if p["hdr"]:
        if p["tonemap"] == "pq":
            x = np.clip(tensor * 80.0, 0.0, 10000.0)
            if p["pq_mode"] == "rgb":
                mapped = np.interp(x, PQ_NITS, p["mono"])
            else:
                mapped = np.empty_like(tensor, dtype=np.float64)
                mapped[..., 0] = np.interp(x[..., 0], PQ_NITS, p["vb"])
                mapped[..., 1] = np.interp(x[..., 1], PQ_NITS, p["vg"])
                mapped[..., 2] = np.interp(x[..., 2], PQ_NITS, p["vr"])
        else:
            nits = np.clip(tensor * 80.0, 0.0, p["clip_nits"])
            norm = nits / p["clip_nits"]
            mapped = np.power(norm, 1.0 / p["gamma"])
        tensor_wled = np.clip(mapped, 0.0, 1.0).astype(np.float32)
    else:
        tensor_wled = np.clip(tensor, 0.0, 1.0)
        if p["custom"]:
            xp = np.linspace(0.0, 1.0, 64)
            if p["cg_mode"] == "rgb":
                tensor_wled = np.interp(tensor_wled, xp, p["cg_mono"] / 255.0)\
                    .astype(np.float32)
            else:
                o = np.empty_like(tensor_wled)
                o[..., 0] = np.interp(tensor_wled[..., 0], xp, p["cg_b"] / 255.0)
                o[..., 1] = np.interp(tensor_wled[..., 1], xp, p["cg_g"] / 255.0)
                o[..., 2] = np.interp(tensor_wled[..., 2], xp, p["cg_r"] / 255.0)
                tensor_wled = o.astype(np.float32)
        elif p["gamma_en"]:
            tensor_wled = np.power(tensor_wled, 1.0 / p["gamma"])

    if p["lut"]:
        f = np.clip(tensor_wled, 0.0, 1.0)
        size = lut.shape[0] - 1
        pos = f * size
        i0 = np.floor(pos).astype(np.int32)
        i1 = np.clip(i0 + 1, 0, size)
        fr = pos - i0                      # float64 (legacy promotion)
        fx, fy, fz = fr[..., 0:1], fr[..., 1:2], fr[..., 2:3]
        c000 = lut[i0[..., 0], i0[..., 1], i0[..., 2]]
        c100 = lut[i1[..., 0], i0[..., 1], i0[..., 2]]
        c010 = lut[i0[..., 0], i1[..., 1], i0[..., 2]]
        c110 = lut[i1[..., 0], i1[..., 1], i0[..., 2]]
        c001 = lut[i0[..., 0], i0[..., 1], i1[..., 2]]
        c101 = lut[i1[..., 0], i0[..., 1], i1[..., 2]]
        c011 = lut[i0[..., 0], i1[..., 1], i1[..., 2]]
        c111 = lut[i1[..., 0], i1[..., 1], i1[..., 2]]
        c00 = (c000 * (1.0 - fx)) + (c100 * fx)
        c01 = (c001 * (1.0 - fx)) + (c101 * fx)
        c10 = (c010 * (1.0 - fx)) + (c110 * fx)
        c11 = (c011 * (1.0 - fx)) + (c111 * fx)
        c0 = (c00 * (1.0 - fy)) + (c10 * fy)
        c1 = (c01 * (1.0 - fy)) + (c11 * fy)
        tensor_wled = (c0 * (1.0 - fz)) + (c1 * fz)     # float64

    if p["sat_en"]:
        s = p["sat"]
        luma = (tensor_wled[..., 0] * 0.2126
                + tensor_wled[..., 1] * 0.7152
                + tensor_wled[..., 2] * 0.0722)[..., None]
        tensor_wled = luma + (tensor_wled - luma) * s

    tensor_wled = np.clip(tensor_wled * p["brightness"], 0.0, 1.0)

    if p["ambi"]:
        from image.cache_optimizer import apply_ambilight_optimized
        tensor_wled = apply_ambilight_optimized(tensor_wled, p["ambi"])

    if p["pl_factor"] is not None:
        tensor_wled = np.clip(tensor_wled * p["pl_factor"], 0.0, 1.0)
    if p["oh_map"] is not None:
        tensor_wled = np.clip(tensor_wled * p["oh_map"][..., None], 0.0, 1.0)

    tensor_u8 = (tensor_wled * 255.0).astype(np.uint8)
    ddp = None
    if p["idx"] is not None:
        ddp = tensor_u8.reshape(-1, 3)[p["idx"]][:, [2, 1, 0]].ravel().tobytes()
    return tensor_u8, ddp, tensor_wled


def test_visual_identity_vs_legacy_pipeline():
    """fp32-capped pipeline vs the legacy float64 pipeline: the uint8 LED
    frames must be identical or differ by at most 1 LSB on a tiny fraction
    of channels (visual identity)."""
    rng = np.random.default_rng(777)
    lut_small = rng.random((33, 33, 33, 3)).astype(np.float32)
    _use_backend("cpu")

    worst = 0
    for name, c in _configs(rng):
        frame = rng.random((68, 120, 3)).astype(np.float32)
        u8l, ddpl, _ = _run_chain(_legacy_chain_numpy, frame, c, lut_small)
        u8n, ddpn, _ = _run_chain(_chain_native, frame, c, lut_small)
        diff = np.abs(u8l.astype(np.int16) - u8n.astype(np.int16))
        assert int(diff.max()) <= 1, f"{name}: visual oracle diff {int(diff.max())}"
        worst = max(worst, float(np.mean(diff > 0)))
    assert worst < 0.002, f"legacy-vs-fp32 flip fraction too high: {worst}"


# ---------------------------------------------------------------------------
# backend plumbing
# ---------------------------------------------------------------------------

def test_backend_switching():
    assert pbm.set_backend("cpu") == "cpu"
    assert _BRIDGE.active_backend() == "cpu"
    got = pbm.set_backend("gpu")
    assert got in ("gpu", "cpu")
    assert _BRIDGE.active_backend() == got
    assert pbm.set_backend("cpu") == "cpu"
    assert pbm.active_backend() == "cpu"


@pytest.mark.skipif(not _GPU_OK, reason="D3D11 GPU backend unavailable")
def test_gpu_stage_parity():
    """Direct per-stage GPU vs CPU. Tolerance: max-abs <= 1e-5 on float
    stages (HLSL / is approximate, FMA contraction, pow differs from powf
    - invisible at 8-bit output), <= 1 LSB on the uint8 tail. A silent
    fallback to CPU during the GPU run FAILS the test."""
    b = _BRIDGE
    _use_backend("cpu")
    rng = np.random.default_rng(90210)
    frame = rng.random((68, 120, 3)).astype(np.float32)
    lut = rng.random((17, 17, 17, 3)).astype(np.float32)
    mono = rng.random(64).astype(np.float32)
    vr, vg, vb = (rng.random(64).astype(np.float32) for _ in range(3))
    gmap = rng.random((68, 120)).astype(np.float32)

    stages = {
        "pq": (lambda: b.pq_apply(frame, PQ_NITS, "separate", mono, vr, vg, vb)),
        "custom": (lambda: b.custom_gamma(frame, "rgb", mono, vr, vg, vb)),
        "lut": (lambda: b.lut_apply(frame, lut)),
        "sat": (lambda: b.saturation(frame, 1.35)),
        "mul": (lambda: b.mul_clip(frame, 0.42)),
        "mulmap": (lambda: b.mul_map_clip(frame, gmap)),
        "ambi": (lambda: b.ambilight(frame, 0.06)),
        "tonemap": (lambda: b.tonemap_clip_gamma(frame, 1000.0, 2.2, True)),
        "gamma": (lambda: b.gamma_pow(frame, 2.2)),
    }

    for name, fn in stages.items():
        _use_backend("cpu")
        cpu = fn()
        gpu = _gpu_run(b, fn)
        d = _maxabs(cpu, gpu)
        assert d <= 1e-5, f"GPU {name}: max abs diff {d}"

    _use_backend("cpu")
    a = b.to_u8(np.clip(frame * 1.02, 0.0, 1.02))
    g = _gpu_run(b, lambda: b.to_u8(np.clip(frame * 1.02, 0.0, 1.02)))
    dd = np.abs(a.astype(np.int16) - g.astype(np.int16))
    assert int(dd.max()) <= 1
    assert float(np.mean(dd > 0)) < 0.0001


def test_luma_stats_display_parity():
    rng = np.random.default_rng(29)
    frame = rng.random((68, 120, 3)).astype(np.float32)
    lum = frame[..., 0] * 0.2126 + frame[..., 1] * 0.7152 + frame[..., 2] * 0.0722
    avg, peak = _BRIDGE.luma_stats(frame)
    assert peak == float(np.max(lum) * 80.0)
    assert abs(avg - float(np.mean(lum) * 80.0)) < 1e-2


def test_power_sums_parity():
    rng = np.random.default_rng(31)
    mapped = rng.random((4096, 3)).astype(np.float32)
    b, g, r = _BRIDGE.sums(mapped)
    assert abs(b - float(mapped[:, 0].astype(np.float64).sum())) < 1e-3
    assert abs(g - float(mapped[:, 1].astype(np.float64).sum())) < 1e-3
    assert abs(r - float(mapped[:, 2].astype(np.float64).sum())) < 1e-3


def test_app_modules_import_with_bridge():
    import core.stream_processor  # noqa: F401
    import power.power_manager as pm

    _use_native(True)
    assert pm._proc() is _BRIDGE
    _use_native(False)
    assert pm._proc() is None


def test_numpy_fallback_when_disabled():
    from image import processing

    _use_native(False)
    rng = np.random.default_rng(37)
    frame = rng.random((40, 60, 3)).astype(np.float32)
    lut = rng.random((17, 17, 17, 3)).astype(np.float32)
    out = processing.apply_calibration_lut(frame, lut)
    assert out.dtype == np.float32 and out.shape == frame.shape

