"""
ctypes facade over spectr_proc.dll - the native processing library.

Backends (processing_backend setting: "cpu" | "gpu"):
  cpu - SSE scalar float32 kernels (default, the reference).
  gpu - D3D11 compute shaders (hardware, automatic WARP fallback). HLSL
        float is 32-bit: the pipeline is capped at fp32 on BOTH backends.
        GPU kernels execute the same float32 formulas as the CPU exports;
        GPU vs CPU parity is max-abs <= 1e-5 per float stage and <= 1 LSB
        (< 0.02 % flips) on the uint8 tail - HLSL `/` and `pow` are
        approximate and the compiler may contract FMA.

Precision policy (fp32 cap): every frame array in the pipeline is
float32 - the DLL, the GPU kernels AND the numpy fallback below all
evaluate in float32 with identical per-operation rounding (verified
against numpy 1.24.3 in _probe/numpy_semantics_probe*.py). The only
float64 arithmetic left in the library is the deterministic scalar
plumbing (segment index of np.linspace, percentile virtual index,
display-only reductions), never element pixel math at >32 bits.

Guarantees enforced at load time:
  * the CPU backend is self-tested against the exact numpy fp32
    reference below (bit-exact) and disabled on any mismatch;
  * switching to GPU runs the same corpus against the CPU backend with
    the documented ULP tolerances; on any failure the backend reverts
    to CPU.
SPECTR_DISABLE_NATIVE=1 keeps the pure numpy path; SPECTR_PROC_STRICT=1
turns self-test failures into exceptions (tests).
"""

import ctypes
import os
import sys
import threading

import numpy as np

from path_utils import get_project_root

_FLOAT32_TAG = 0
_FLOAT64_TAG = 1

_lock = threading.Lock()
_state = {"bridge": None, "tried": False}


def _dll_path() -> str:
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, "dll", "spectr_proc.dll")
    root = get_project_root()
    p = os.path.join(root, "dll", "spectr_proc.dll")
    if os.path.exists(p):
        return p
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "spectr_proc.dll")


def _c(arr: np.ndarray):
    """Raw data pointer for c_void_p argtypes. Passing the int directly
    avoids allocating a c_void_p wrapper per call (per-frame latency)."""
    return arr.ctypes.data


# ---------------------------------------------------------------------------
# fp32 numpy reference helpers (the EXACT fallback formulas of the pipeline
# and the reference the DLL self-test compares against)
# ---------------------------------------------------------------------------

def interp_f32(x, xp, fp):
    """float32 equivalent of np.interp with the CPU/GPU segment semantics:
    y = slope*(x-xp[i]) + fp[i] in float32 (mul then add, single roundings);
    x < xp[0] -> fp[0]; x >= xp[-1] (or NaN) -> fp[-1]."""
    x = np.ascontiguousarray(x, dtype=np.float32)
    xp = np.ascontiguousarray(xp, dtype=np.float32)
    fp = np.ascontiguousarray(fp, dtype=np.float32)
    slope = ((fp[1:] - fp[:-1]) / (xp[1:] - xp[:-1])).astype(np.float32)
    x64 = x.astype(np.float64)
    xp64 = xp.astype(np.float64)
    j = np.clip(np.searchsorted(xp64, x64, side="right") - 1, 0, len(xp) - 2)
    below = x < xp[0]
    above = ~(x < xp[-1])          # includes x >= xp[-1] and NaN
    t = (x - xp[j]).astype(np.float32)
    y = (slope[j] * t).astype(np.float32)
    y = (y + fp[j]).astype(np.float32)
    out = np.where(below, fp[0], np.where(above, fp[-1], y))
    return out.astype(np.float32)


def percentile90_axis_f32(sv_sorted_f32, n, axis_take):
    """fp32 np.percentile(x, 90, 'linear') kernel over a SORTED array:
    virtual index 0.9*(n-1) (double scalar), per-element float32:
    t < 0.5 ? a + d*(float)t : b - d*(float)(1-t), d = b - a (f32)."""
    a = np.take(sv_sorted_f32, 0, axis=0)
    if n == 1:
        return a.astype(np.float32)
    idx = 0.9 * (n - 1)
    i0 = int(np.floor(idx))
    t = idx - i0
    i1 = min(i0 + 1, n - 1)
    a = np.take(sv_sorted_f32, i0, axis=0).astype(np.float32)
    b = np.take(sv_sorted_f32, i1, axis=0).astype(np.float32)
    d = (b - a).astype(np.float32)
    if t < 0.5:
        return (a + (d * np.float32(t)).astype(np.float32)).astype(np.float32)
    return (b - (d * np.float32(1.0 - t)).astype(np.float32)).astype(np.float32)


def edge_accum_f32(region_f32, axis):
    """np.mean + np.percentile(90) edge accumulation, fp32-capped:
    (1-0.6)*mean + 0.6*bright with float32 constants and ops."""
    mean = np.mean(region_f32, axis=axis).astype(np.float32)
    sv = np.sort(region_f32, axis=axis).astype(np.float32)
    sv = np.moveaxis(sv, axis, 0)
    bright = percentile90_axis_f32(sv, region_f32.shape[axis], axis)
    return (mean * np.float32(1 - 0.6) + bright * np.float32(0.6)).astype(np.float32)


def ambilight_f32_ref(frame, percent, power=2.0):
    """The exact fp32 reference of apply_ambilight (cache_optimizer
    'optimized' semantics with the fp32 cap)."""
    frame = np.ascontiguousarray(frame, dtype=np.float32)
    if percent <= 0:
        return frame.copy()
    h, w = frame.shape[:2]
    dx = max(1, int(w * percent))
    dy = max(1, int(h * percent))

    top_mean = edge_accum_f32(frame[:dy, :, :], 0)
    bot_mean = edge_accum_f32(frame[h - dy:h, :, :], 0)
    left_mean = edge_accum_f32(frame[:, :dx, :], 1)
    right_mean = edge_accum_f32(frame[:, w - dx:w, :], 1)

    out = frame.copy()
    y = np.arange(h, dtype=np.float32)[:, None]
    x = np.arange(w, dtype=np.float32)[None, :]
    top_d = np.clip(y / dy, 0, 1)
    bot_d = np.clip((h - 1 - y) / dy, 0, 1)
    left_d = np.clip(x / dx, 0, 1)
    right_d = np.clip((w - 1 - x) / dx, 0, 1)
    top_w = np.repeat(np.power(1.0 - top_d.flatten(), power)[:, None], w, axis=1)
    bot_w = np.repeat(np.power(1.0 - bot_d.flatten(), power)[:, None], w, axis=1)
    left_w = np.repeat(np.power(1.0 - left_d.flatten(), power)[None, :], h, axis=0)
    right_w = np.repeat(np.power(1.0 - right_d.flatten(), power)[None, :], h, axis=0)
    sum_w = top_w + bot_w + left_w + right_w          # left-assoc grouping
    sum_w = np.where(sum_w == 0, 1.0, sum_w)
    top_w /= sum_w
    bot_w /= sum_w
    left_w /= sum_w
    right_w /= sum_w
    ambi = (
        top_mean[None, :, :] * top_w[..., None]
        + bot_mean[None, :, :] * bot_w[..., None]
        + left_mean[:, None, :] * left_w[..., None]
        + right_mean[:, None, :] * right_w[..., None]
    ).astype(np.float32)
    mask = (y < dy) | (y >= h - dy) | (x < dx) | (x >= w - dx)
    out[mask] = ambi[mask]
    return out


PQ_NITS_REF = None  # filled by tests / app side


def f32(a) -> np.ndarray:
    """fp32 cap + C-contiguous (external float64 LUTs/curves are downcast
    at apply time, matching the pipeline precision policy)."""
    return np.ascontiguousarray(a, dtype=np.float32)


# ---------------------------------------------------------------------------
# bridge
# ---------------------------------------------------------------------------

class SpectrProcBridge:
    """Thread-safe facade. Every stage method is fp32 in / fp32 out and
    routes to the active backend (cpu reference / d3d11 gpu)."""

    def __init__(self, path: str):
        self.dll = ctypes.CDLL(path)
        self._setup()
        self._backend = "cpu"
        self._gpu_ok = None          # None = not probed yet
        self._gpu_name = None
        self._gpu_warned = False
        self._lut_refs = {}          # ptr -> array (keeps LUT addresses alive)

    # ---------------------------------------------------------------- setup

    def _setup(self):
        d = self.dll
        VP = ctypes.c_void_p
        I64 = ctypes.c_longlong
        INT = ctypes.c_int
        D = ctypes.c_double

        d.sp_version.argtypes = []
        d.sp_version.restype = INT

        d.sp_set_threads.argtypes = [INT]
        d.sp_set_threads.restype = None

        d.sp_luma_stats.argtypes = [VP, I64, ctypes.POINTER(D), ctypes.POINTER(D)]
        d.sp_luma_stats.restype = None

        d.sp_pq_apply.argtypes = [VP, I64, INT, VP, I64, VP, VP, VP, VP, VP]
        d.sp_pq_apply.restype = None

        d.sp_tonemap_clip_gamma.argtypes = [VP, I64, D, D, INT, VP]
        d.sp_tonemap_clip_gamma.restype = None

        d.sp_gamma_pow.argtypes = [VP, I64, D, VP]
        d.sp_gamma_pow.restype = None

        d.sp_custom_gamma.argtypes = [VP, I64, INT, VP, VP, VP, VP, VP]
        d.sp_custom_gamma.restype = None

        d.sp_lut_apply.argtypes = [VP, I64, VP, INT, VP]
        d.sp_lut_apply.restype = None

        d.sp_generate_lut.argtypes = [VP, INT, VP]
        d.sp_generate_lut.restype = None

        d.sp_saturation.argtypes = [VP, I64, D, VP]
        d.sp_saturation.restype = None

        d.sp_mul_clip.argtypes = [VP, I64, D, VP]
        d.sp_mul_clip.restype = None

        d.sp_mul_map_clip.argtypes = [VP, I64, VP, VP]
        d.sp_mul_map_clip.restype = None

        d.sp_clip01.argtypes = [VP, I64, VP]
        d.sp_clip01.restype = None

        d.sp_ambilight.argtypes = [VP, INT, INT, D, D, VP]
        d.sp_ambilight.restype = None

        d.sp_to_u8.argtypes = [VP, I64, VP]
        d.sp_to_u8.restype = None

        d.sp_ddp_gather.argtypes = [VP, I64, VP, I64, VP]
        d.sp_ddp_gather.restype = None

        d.sp_gather_rows.argtypes = [VP, I64, VP, I64, VP]
        d.sp_gather_rows.restype = None

        d.sp_mask_zero.argtypes = [VP, I64, VP, VP]
        d.sp_mask_zero.restype = None

        d.sp_sums.argtypes = [VP, I64, ctypes.POINTER(D), ctypes.POINTER(D), ctypes.POINTER(D)]
        d.sp_sums.restype = None

        d.sp_gather_sums_masked.argtypes = [VP, I64, VP, I64, VP,
                                            ctypes.POINTER(D), ctypes.POINTER(D),
                                            ctypes.POINTER(D), ctypes.POINTER(I64)]
        d.sp_gather_sums_masked.restype = None

        # GPU backend (optional - present in ABI v2 builds); every GPU entry
        # point except release/forget returns 1 = OK, 0 = failed.
        self._gpu = {}
        try:
            for name, args, rest_int in (
                ("sp_gpu_probe", [], True),
                ("sp_gpu_is_warp", [], True),
                ("sp_gpu_lut_apply", [VP, I64, VP, INT, VP], True),
                ("sp_gpu_lut_forget", [], False),
                ("sp_gpu_pq_apply", [VP, I64, INT, VP, I64, VP, VP, VP, VP, VP], True),
                ("sp_gpu_tonemap_clip_gamma", [VP, I64, D, D, INT, VP], True),
                ("sp_gpu_gamma_pow", [VP, I64, D, VP], True),
                ("sp_gpu_custom_gamma", [VP, I64, INT, VP, VP, VP, VP, VP], True),
                ("sp_gpu_saturation", [VP, I64, D, VP], True),
                ("sp_gpu_mul_clip", [VP, I64, D, VP], True),
                ("sp_gpu_mul_map_clip", [VP, I64, VP, VP], True),
                ("sp_gpu_to_u8", [VP, I64, VP], True),
                ("sp_gpu_ambilight", [VP, INT, INT, D, D, VP], True),
                ("sp_gpu_release", [], False),
            ):
                fn = getattr(d, name)
                fn.argtypes = args
                fn.restype = INT if rest_int else None
            self._gpu["fns"] = True
        except AttributeError:
            self._gpu = {}

    # --------------------------------------------------------------- backend

    def gpu_available(self) -> bool:
        if self._gpu_ok is None:
            if not self._gpu:
                self._gpu_ok = False
            else:
                try:
                    self._gpu_ok = bool(self.dll.sp_gpu_probe())
                except Exception:
                    self._gpu_ok = False
                if self._gpu_ok:
                    self._gpu_name = ("D3D11 WARP (software)"
                                      if self.dll.sp_gpu_is_warp()
                                      else "D3D11 hardware")
        return self._gpu_ok

    def set_backend(self, name: str) -> str:
        """Request "cpu" or "gpu"; returns the ACTIVE backend (gpu falls
        back to cpu when the device/shaders are unavailable or the GPU
        self-test fails)."""
        name = "gpu" if str(name).lower() == "gpu" else "cpu"
        if name == "gpu":
            if not self.gpu_available():
                print("[WARN] GPU processing requested but D3D11 is not "
                      "available - staying on CPU")
                self._backend = "cpu"
                return "cpu"
            if self._backend != "gpu":
                try:
                    _selftest_gpu(self)
                except Exception as e:
                    print(f"[WARN] GPU self-test failed, staying on CPU: {e}")
                    self._backend = "cpu"
                    return "cpu"
                self._backend = "gpu"
                print(f"[OK] GPU processing enabled ({self._gpu_name})")
        else:
            if self._backend == "gpu":
                try:
                    self.dll.sp_gpu_lut_forget()
                except Exception:
                    pass
            self._backend = "cpu"
            print("[INFO] processing backend: CPU")
        return self._backend

    def active_backend(self) -> str:
        return self._backend

    def backend_info(self) -> str:
        if self._backend == "gpu":
            return f"GPU ({self._gpu_name})"
        return "CPU"

    @property
    def _use_gpu(self) -> bool:
        return self._backend == "gpu" and self._gpu_ok

    def _gpu_fail(self, stage: str, rc):
        if rc:
            return True
        if not getattr(self, "_gpu_warned", False):
            self._gpu_warned = True
            print(f"[WARN] GPU stage {stage} failed, falling back to CPU")
            self.set_backend("cpu")
        return False

    # ---------------------------------------------------------------- stats
    # (always CPU: reductions are double-accumulated display values)

    def luma_stats(self, frame: np.ndarray):
        a = f32(frame)
        n = a.size // 3
        avg = ctypes.c_double(0.0)
        peak = ctypes.c_double(0.0)
        self.dll.sp_luma_stats(_c(a), n, ctypes.byref(avg), ctypes.byref(peak))
        return avg.value, peak.value

    # ---------------------------------------------------------------- curves

    def pq_apply(self, frame, nits, mode, mono, vr, vg, vb):
        a = f32(frame)
        nits = f32(nits)
        mono = f32(mono)
        vr, vg, vb = f32(vr), f32(vg), f32(vb)
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        m = 0 if mode == "rgb" else 1
        if self._use_gpu and self._gpu_fail(
                "pq", self.dll.sp_gpu_pq_apply(
                    _c(a), n, m, _c(nits), nits.size, _c(mono),
                    _c(vr), _c(vg), _c(vb), _c(out))):
            return out
        self.dll.sp_pq_apply(_c(a), n, m, _c(nits), nits.size, _c(mono),
                             _c(vr), _c(vg), _c(vb), _c(out))
        return out

    def tonemap_clip_gamma(self, frame, clip_nits, gamma, gamma_enabled):
        a = f32(frame)
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        if self._use_gpu and self._gpu_fail(
                "tonemap", self.dll.sp_gpu_tonemap_clip_gamma(
                    _c(a), n, float(clip_nits), float(gamma),
                    1 if gamma_enabled else 0, _c(out))):
            return out
        self.dll.sp_tonemap_clip_gamma(_c(a), n, float(clip_nits), float(gamma),
                                       1 if gamma_enabled else 0, _c(out))
        return out

    def gamma_pow(self, frame, gamma):
        a = f32(frame)
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        if self._use_gpu and self._gpu_fail(
                "gamma", self.dll.sp_gpu_gamma_pow(_c(a), n, float(gamma), _c(out))):
            return out
        self.dll.sp_gamma_pow(_c(a), n, float(gamma), _c(out))
        return out

    def custom_gamma(self, frame, mode, mono, vr, vg, vb):
        a = f32(frame)
        mono, vr, vg, vb = f32(mono), f32(vr), f32(vg), f32(vb)
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        m = 0 if mode == "rgb" else 1
        if self._use_gpu and self._gpu_fail(
                "custom-gamma", self.dll.sp_gpu_custom_gamma(
                    _c(a), n, m, _c(mono), _c(vr), _c(vg), _c(vb), _c(out))):
            return out
        self.dll.sp_custom_gamma(_c(a), n, m, _c(mono), _c(vr), _c(vg), _c(vb), _c(out))
        return out

    # ------------------------------------------------------------------ LUT

    def lut_apply(self, frame, lut):
        a = f32(frame)
        lut_arr = f32(lut)      # fp32 cap: external float64 LUTs downcast here
        if a.ndim < 2 or a.shape[-1] != 3 or lut_arr.ndim != 4 or lut_arr.shape[-1] != 3:
            raise ValueError("bad lut/frame shape")
        if lut_arr.shape[0] != lut_arr.shape[1] or lut_arr.shape[0] != lut_arr.shape[2]:
            raise ValueError("bad lut shape")
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        if self._use_gpu:
            # keep the array alive so the DLL pointer cache key stays valid
            self._lut_refs[lut_arr.ctypes.data] = lut_arr
            if len(self._lut_refs) > 8:
                self._lut_refs = {lut_arr.ctypes.data: lut_arr}
                self.dll.sp_gpu_lut_forget()
            if self._gpu_fail("lut", self.dll.sp_gpu_lut_apply(
                    _c(a), n, _c(lut_arr), int(lut_arr.shape[0]) - 1, _c(out))):
                return out
        self.dll.sp_lut_apply(_c(a), n, _c(lut_arr), int(lut_arr.shape[0]) - 1, _c(out))
        return out

    def generate_lut(self, calibration: dict, size: int):
        order = ("white", "red", "green", "blue", "yellow", "cyan", "magenta")
        cal = np.array([[float(v) for v in calibration[k]] for k in order],
                       dtype=np.float32)
        out = np.empty((size, size, size, 3), dtype=np.float32)
        self.dll.sp_generate_lut(_c(cal), int(size), _c(out))
        return out

    # ------------------------------------------------------------- pixel ops

    def saturation(self, frame, strength):
        a = f32(frame)
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        if self._use_gpu and self._gpu_fail(
                "saturation", self.dll.sp_gpu_saturation(
                    _c(a), n, float(strength), _c(out))):
            return out
        self.dll.sp_saturation(_c(a), n, float(strength), _c(out))
        return out

    def mul_clip(self, frame, factor):
        a = f32(frame)
        n = a.size // 3
        out = np.empty(a.shape, dtype=np.float32)
        if self._use_gpu and self._gpu_fail(
                "mul_clip", self.dll.sp_gpu_mul_clip(
                    _c(a), n, float(factor), _c(out))):
            return out
        self.dll.sp_mul_clip(_c(a), n, float(factor), _c(out))
        return out

    def mul_map_clip(self, frame, gain_map):
        a = f32(frame)
        g = f32(gain_map)
        n = a.size // 3
        if g.size != n:
            raise ValueError("gain map size mismatch")
        out = np.empty(a.shape, dtype=np.float32)
        if self._use_gpu and self._gpu_fail(
                "mul_map", self.dll.sp_gpu_mul_map_clip(
                    _c(a), n, _c(g), _c(out))):
            return out
        self.dll.sp_mul_map_clip(_c(a), n, _c(g), _c(out))
        return out

    def clip01(self, frame):
        a = f32(frame)
        out = np.empty(a.shape, dtype=np.float32)
        self.dll.sp_clip01(_c(a), a.size // 3, _c(out))
        return out

    def ambilight(self, frame, percent, power=2.0):
        a = f32(frame)
        if a.ndim != 3 or a.shape[2] != 3:
            raise ValueError("bad frame shape")
        out = np.empty(a.shape, dtype=np.float32)
        h, w = a.shape[:2]
        if self._use_gpu and self._gpu_fail(
                "ambilight", self.dll.sp_gpu_ambilight(
                    _c(a), h, w, float(percent), float(power), _c(out))):
            return out
        self.dll.sp_ambilight(_c(a), h, w, float(percent), float(power), _c(out))
        return out

    # ------------------------------------------------------- quantize/gather

    def to_u8(self, frame):
        a = f32(frame)
        out = np.empty(a.shape, dtype=np.uint8)
        n = a.size // 3
        if self._use_gpu and self._gpu_fail(
                "to_u8", self.dll.sp_gpu_to_u8(_c(a), n, _c(out))):
            return out
        self.dll.sp_to_u8(_c(a), n, _c(out))
        return out

    def ddp_gather(self, frame_u8: np.ndarray, idx: np.ndarray) -> bytes:
        a = np.ascontiguousarray(frame_u8, dtype=np.uint8)
        i = np.ascontiguousarray(idx, dtype=np.int32)
        out = np.empty(i.size * 3, dtype=np.uint8)
        self.dll.sp_ddp_gather(_c(a), a.size // 3, _c(i), i.size, _c(out))
        return out.tobytes()

    def gather_rows(self, frame: np.ndarray, idx: np.ndarray):
        a = f32(frame)
        i = np.ascontiguousarray(idx, dtype=np.int32)
        out = np.empty((i.size, 3), dtype=np.float32)
        self.dll.sp_gather_rows(_c(a), a.size // 3, _c(i), i.size, _c(out))
        return out

    def mask_zero(self, rgb: np.ndarray, mask: np.ndarray):
        a = f32(rgb)
        m = np.ascontiguousarray(mask, dtype=np.uint8)
        out = np.empty_like(a)
        self.dll.sp_mask_zero(_c(a), a.shape[0], _c(m), _c(out))
        return out

    # --------------------------------------------------------------- sums

    def sums(self, rgb2d: np.ndarray):
        a = f32(rgb2d)
        s0, s1, s2 = ctypes.c_double(), ctypes.c_double(), ctypes.c_double()
        self.dll.sp_sums(_c(a), a.shape[0],
                         ctypes.byref(s0), ctypes.byref(s1), ctypes.byref(s2))
        return s0.value, s1.value, s2.value

    def gather_sums_masked(self, rgb: np.ndarray, idx: np.ndarray, mask):
        a = f32(rgb)
        i = np.ascontiguousarray(idx, dtype=np.int32)
        if mask is None:
            m_ptr = None
        else:
            mk = np.ascontiguousarray(mask, dtype=np.uint8)
            m_ptr = _c(mk)
        s0, s1, s2, n = (ctypes.c_double(), ctypes.c_double(),
                         ctypes.c_double(), ctypes.c_longlong())
        self.dll.sp_gather_sums_masked(_c(a), a.size // 3, _c(i), i.size, m_ptr,
                                       ctypes.byref(s0), ctypes.byref(s1),
                                       ctypes.byref(s2), ctypes.byref(n))
        return s0.value, s1.value, s2.value, n.value


# ---------------------------------------------------------------------------
# parity checks
# ---------------------------------------------------------------------------

def _same(a, b):
    a = np.ascontiguousarray(a)
    b = np.ascontiguousarray(b)
    return (a.dtype == b.dtype and a.shape == b.shape
            and np.array_equal(a.view(np.uint8), b.view(np.uint8)))


def _ulp(a, b):
    """max ULP distance between two float32 arrays (IEEE-ordered int map)."""
    ia = np.ascontiguousarray(a, dtype=np.float32).view(np.int32).astype(np.int64)
    ib = np.ascontiguousarray(b, dtype=np.float32).view(np.int32).astype(np.int64)
    ia = np.where(ia < 0, 0x80000000 - ia, ia)
    ib = np.where(ib < 0, 0x80000000 - ib, ib)
    return int(np.max(np.abs(ia - ib))) if ia.size else 0


def _maxabs(a, b) -> float:
    return float(np.max(np.abs(np.asarray(a, dtype=np.float64)
                               - np.asarray(b, dtype=np.float64))))


def _gen_lut_ref(calibration, size):
    grid = np.linspace(0.0, 1.0, size, dtype=np.float32)
    rr = np.broadcast_to(grid.reshape(size, 1, 1), (size, size, size)).copy()
    gg = np.broadcast_to(grid.reshape(1, size, 1), (size, size, size)).copy()
    bb = np.broadcast_to(grid.reshape(1, 1, size), (size, size, size)).copy()
    lut = np.empty((size, size, size, 3), dtype=np.float32)
    lut[..., 0] = rr * calibration["white"][0]
    lut[..., 1] = gg * calibration["white"][1]
    lut[..., 2] = bb * calibration["white"][2]
    luma = lut[..., 0] * 0.2126 + lut[..., 1] * 0.7152 + lut[..., 2] * 0.0722
    boost = np.clip(0.25 + 0.75 * luma, 0.25, 1.0)
    maxc = np.maximum.reduce([lut[..., 0], lut[..., 1], lut[..., 2]])
    chroma = maxc - np.minimum.reduce([lut[..., 0], lut[..., 1], lut[..., 2]])
    chroma = np.true_divide(chroma, maxc + 1e-5)
    chroma = np.power(chroma, 0.7)
    weight = chroma * boost

    def dom(a, b, c):
        return np.clip(a - np.maximum(b, c), 0.0, 1.0)

    red_w = dom(lut[..., 0], lut[..., 1], lut[..., 2])
    green_w = dom(lut[..., 1], lut[..., 0], lut[..., 2])
    blue_w = dom(lut[..., 2], lut[..., 0], lut[..., 1])
    yellow_w = np.clip(np.minimum(lut[..., 0], lut[..., 1]) - lut[..., 2], 0.0, 1.0)
    cyan_w = np.clip(np.minimum(lut[..., 1], lut[..., 2]) - lut[..., 0], 0.0, 1.0)
    magenta_w = np.clip(np.minimum(lut[..., 0], lut[..., 2]) - lut[..., 1], 0.0, 1.0)
    red_w = np.power(red_w, 1.4) * weight
    green_w = np.power(green_w, 1.4) * weight
    blue_w = np.power(blue_w, 1.4) * weight
    yellow_w = np.power(yellow_w, 1.3) * weight
    cyan_w = np.power(cyan_w, 1.3) * weight
    magenta_w = np.power(magenta_w, 1.3) * weight
    corr = {k: np.array(calibration[k], dtype=np.float32) - 1.0
            for k in ("red", "green", "blue", "yellow", "cyan", "magenta")}
    lut *= (1.0
            + red_w[..., None] * corr["red"]
            + green_w[..., None] * corr["green"]
            + blue_w[..., None] * corr["blue"]
            + yellow_w[..., None] * corr["yellow"]
            + cyan_w[..., None] * corr["cyan"]
            + magenta_w[..., None] * corr["magenta"])
    return np.ascontiguousarray(np.clip(lut, 0.0, 1.0).astype(np.float32))


def _lut_apply_ref(frame, lut):
    frame = f32(frame)
    lut = f32(lut)
    size = lut.shape[0] - 1
    pos = frame * np.float32(size)
    i0 = np.floor(pos).astype(np.int32)
    i1 = np.clip(i0 + 1, 0, size)
    f = (pos - i0.astype(np.float32)).astype(np.float32)   # fp32 cap
    fx, fy, fz = f[..., 0:1], f[..., 1:2], f[..., 2:3]
    one = np.float32(1.0)
    c000 = lut[i0[..., 0], i0[..., 1], i0[..., 2]]
    c100 = lut[i1[..., 0], i0[..., 1], i0[..., 2]]
    c010 = lut[i0[..., 0], i1[..., 1], i0[..., 2]]
    c110 = lut[i1[..., 0], i1[..., 1], i0[..., 2]]
    c001 = lut[i0[..., 0], i0[..., 1], i1[..., 2]]
    c101 = lut[i1[..., 0], i0[..., 1], i1[..., 2]]
    c011 = lut[i0[..., 0], i1[..., 1], i1[..., 2]]
    c111 = lut[i1[..., 0], i1[..., 1], i1[..., 2]]
    c00 = (c000 * (one - fx)) + (c100 * fx)
    c01 = (c001 * (one - fx)) + (c101 * fx)
    c10 = (c010 * (one - fx)) + (c110 * fx)
    c11 = (c011 * (one - fx)) + (c111 * fx)
    c0 = (c00 * (one - fy)) + (c10 * fy)
    c1 = (c01 * (one - fy)) + (c11 * fy)
    return ((c0 * (one - fz)) + (c1 * fz)).astype(np.float32)


def _sat_ref(t, strength):
    t = f32(t)
    s = np.float32(strength)
    luma = (t[..., 0] * np.float32(0.2126) + t[..., 1] * np.float32(0.7152)
            + t[..., 2] * np.float32(0.0722)).astype(np.float32)
    return (luma[..., None] + ((t - luma[..., None]) * s)).astype(np.float32)


def _frames(rng):
    yield rng.random((68, 120, 3)).astype(np.float32)
    yield np.clip(rng.standard_normal((13, 17, 3)) * 0.4 + 0.5, 0, 1).astype(np.float32)
    yield (rng.random((200, 120, 3)) ** 2).astype(np.float32)


_PQ_NITS = np.array([
    0, 0.1, 0.2, 0.4, 0.6, 0.8, 1, 1.4, 1.8, 2.2, 2.6, 3, 3.5, 4, 4.5, 5,
    6, 7, 8, 9, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140,
    160, 180, 200, 220, 240, 260, 280, 300, 320, 360, 400, 440, 480, 520,
    560, 600, 640, 680, 720, 760, 800, 900, 1000, 1200, 1500, 2000, 3000,
    5000, 8000, 10000], dtype=np.float32)


def _corpus(b: SpectrProcBridge, rng):
    """Yield (name, cpu_out, gpu_out) pairs for every GPU-dispatched stage.
    A GPU call that silently falls back to CPU (rc=0) is a self-test ERROR,
    never a silent cpu==cpu pass."""
    frames = list(_frames(rng))
    lut = rng.random((17, 17, 17, 3)).astype(np.float32)
    mono = rng.random(64).astype(np.float32)
    vr, vg, vb = (rng.random(64).astype(np.float32) for _ in range(3))
    gmap = rng.random((68, 120)).astype(np.float32)

    def both(name, fn):
        b._backend = "cpu"
        cpu = fn(b)
        b._backend = "gpu"
        warned = b._gpu_warned
        gpu = fn(b)
        if b._backend != "gpu":
            b._backend = "cpu"
            b._gpu_warned = warned
            raise AssertionError(f"GPU self-test: {name} stage failed on GPU")
        return name, cpu, gpu

    for frame in frames:
        yield both("pq-rgb", lambda bb, f=frame:
                   bb.pq_apply(f, _PQ_NITS, "rgb", mono, vr, vg, vb))
        yield both("pq-sep", lambda bb, f=frame:
                   bb.pq_apply(f, _PQ_NITS, "separate", mono, vr, vg, vb))
        yield both("tonemap", lambda bb, f=frame:
                   bb.tonemap_clip_gamma(f, 1000.0, 2.2, True))
        yield both("gamma", lambda bb, f=frame: bb.gamma_pow(f, 2.2))
        yield both("custom", lambda bb, f=frame:
                   bb.custom_gamma(f, "rgb", mono, vr, vg, vb))
        yield both("lut", lambda bb, f=frame: bb.lut_apply(f, lut))
        yield both("sat", lambda bb, f=frame: bb.saturation(f, 1.35))
        yield both("mul", lambda bb, f=frame: bb.mul_clip(f, 0.42))
        if frame.shape[:2] == (68, 120):
            yield both("mulmap", lambda bb, f=frame: bb.mul_map_clip(f, gmap))
            # weights (powf) and edge colors are computed on the CPU for
            # BOTH backends; the GPU runs the per-pixel blend
            yield both("ambi", lambda bb, f=frame: bb.ambilight(f, 0.09))
        yield both("u8", lambda bb, f=frame: bb.to_u8(f * np.float32(1.0005)))


def _selftest(b: SpectrProcBridge) -> int:
    """CPU backend vs the exact numpy fp32 reference (bit-identical)."""
    rng = np.random.default_rng(1234)
    ok = 0

    def chk(name, got, ref):
        nonlocal ok
        if not _same(got, ref):
            raise AssertionError(f"native/DLL parity failure: {name}")
        ok += 1

    for frame in _frames(rng):
        mono = rng.random(64).astype(np.float32)
        vr, vg, vb = (rng.random(64).astype(np.float32) for _ in range(3))

        x = np.clip(frame * 80.0, 0.0, 10000.0)
        chk("pq-rgb", b.pq_apply(frame, _PQ_NITS, "rgb", mono, vr, vg, vb),
            interp_f32(x, _PQ_NITS, mono))
        sep = np.empty_like(frame)
        sep[..., 0] = interp_f32(x[..., 0], _PQ_NITS, vb)
        sep[..., 1] = interp_f32(x[..., 1], _PQ_NITS, vg)
        sep[..., 2] = interp_f32(x[..., 2], _PQ_NITS, vr)
        chk("pq-sep", b.pq_apply(frame, _PQ_NITS, "separate", mono, vr, vg, vb), sep)

        chk("tonemap", b.tonemap_clip_gamma(frame, 1000.0, 2.2, True),
            np.power(np.clip(frame * 80.0, 0.0, 1000.0) / 1000.0, 1.0 / 2.2))
        chk("tonemap-off", b.tonemap_clip_gamma(frame, 600.0, 2.2, False),
            np.clip(frame * 80.0, 0.0, 600.0) / 600.0)

        for g in (1.0, 1.7, 2.2, 2.8):
            chk(f"gamma-{g}", b.gamma_pow(frame, g), np.power(frame, 1.0 / g))

        xp32 = np.linspace(0.0, 1.0, 64).astype(np.float32)
        chk("custom-rgb", b.custom_gamma(frame, "rgb", mono, vr, vg, vb),
            interp_f32(frame, xp32, mono / 255.0))
        csep = np.empty_like(frame)
        csep[..., 0] = interp_f32(frame[..., 0], xp32, vb / 255.0)
        csep[..., 1] = interp_f32(frame[..., 1], xp32, vg / 255.0)
        csep[..., 2] = interp_f32(frame[..., 2], xp32, vr / 255.0)
        chk("custom-sep", b.custom_gamma(frame, "separate", mono, vr, vg, vb), csep)

        lut32 = rng.random((9, 9, 9, 3)).astype(np.float32)
        chk("lut", b.lut_apply(frame, lut32), _lut_apply_ref(frame, lut32))
        lut64 = rng.random((17, 17, 17, 3))          # fp32 cap downcast
        chk("lut-from-f64", b.lut_apply(frame, lut64),
            _lut_apply_ref(frame, lut64))

        for s in (0.0, 0.7, 1.3, 2.0):
            chk(f"sat-{s}", b.saturation(frame, s), _sat_ref(frame, s))

        for s in (0.0, 0.312345, 1.0, 1.9):
            chk(f"mul-{s}", b.mul_clip(frame, s), np.clip(frame * s, 0.0, 1.0))

        gmap = rng.random(frame.shape[:2]).astype(np.float32)
        chk("map", b.mul_map_clip(frame, gmap),
            np.clip(frame * gmap[..., None], 0.0, 1.0))
        chk("clip01", b.clip01(frame), np.clip(frame, 0.0, 1.0))

        for p in (0.03, 0.06, 0.09):
            chk(f"ambi-{p}", b.ambilight(frame, p), ambilight_f32_ref(frame, p))
        wild = np.clip(frame * np.float32(1.02), 0.0, np.float32(1.02))
        chk("u8", b.to_u8(wild), (wild * 255.0).astype(np.uint8))

    frame = rng.random((68, 120, 3)).astype(np.float32)
    lum = (frame[..., 0] * 0.2126 + frame[..., 1] * 0.7152
           + frame[..., 2] * 0.0722)
    avg, peak = b.luma_stats(frame)
    if peak != float(np.max(lum) * 80.0):
        raise AssertionError("luma peak mismatch")
    if abs(avg - float(np.mean(lum) * 80.0)) > 1e-2:
        raise AssertionError("luma avg mismatch")
    ok += 2

    cals = [
        {k: [1.0, 1.0, 1.0] for k in
         ("white", "red", "green", "blue", "yellow", "cyan", "magenta")},
        {"white": [1.0, 0.95, 1.05], "red": [1.2, 0.8, 0.9],
         "green": [0.9, 1.15, 0.85], "blue": [0.85, 1.05, 1.3],
         "yellow": [1.1, 1.2, 0.7], "cyan": [0.8, 1.1, 1.2],
         "magenta": [1.3, 0.75, 1.15]},
    ]
    for cal in cals:
        for size in (8, 17, 32):
            chk(f"genlut-{size}", b.generate_lut(cal, size), _gen_lut_ref(cal, size))

    rgb = rng.random((68, 120, 3)).astype(np.float32)
    idx = rng.choice(rgb.size // 3, size=911, replace=False).astype(np.int32)
    u8 = b.to_u8(rgb)
    flat = rgb.reshape(-1, 3)
    chk("ddp", np.frombuffer(b.ddp_gather(u8, idx), dtype=np.uint8).reshape(-1, 3),
        u8.reshape(-1, 3)[idx][:, [2, 1, 0]])
    chk("gather", b.gather_rows(rgb, idx), flat[idx])
    mask = rng.random(idx.size) > 0.35
    s0, s1, s2 = b.sums(flat[idx])
    if max(abs(s0 - flat[idx][:, 0].astype(np.float64).sum()),
           abs(s1 - flat[idx][:, 1].astype(np.float64).sum()),
           abs(s2 - flat[idx][:, 2].astype(np.float64).sum())) > 1e-3:
        raise AssertionError("sums mismatch")
    r0, r1, r2, n = b.gather_sums_masked(rgb, idx, mask)
    sel = flat[idx][mask]
    if n != int(mask.sum()) or max(abs(r0 - sel[:, 0].astype(np.float64).sum()),
                                   abs(r1 - sel[:, 1].astype(np.float64).sum()),
                                   abs(r2 - sel[:, 2].astype(np.float64).sum())) > 1e-3:
        raise AssertionError("gather_sums_masked mismatch")
    ok += 3
    return ok


def _selftest_gpu(b: SpectrProcBridge) -> int:
    """GPU vs CPU tolerances: HLSL float is 32-bit but division is
    approximate and the compiler contracts FMA, so exact per-ULP agreement
    is not achievable where cancellation happens. Criteria that match the
    visual guarantee: float stage max-abs <= 1e-5 (frames are 0..1),
    uint8 tail <= 1 LSB with < 0.02 % flips."""
    rng = np.random.default_rng(90210)
    ok = 0
    for name, cpu, gpu in _corpus(b, rng):
        if gpu is None:
            continue
        if cpu.dtype == np.uint8:
            diff = np.abs(cpu.astype(np.int16) - gpu.astype(np.int16))
            if int(diff.max()) > 1:
                raise AssertionError(f"GPU parity {name}: u8 diff {int(diff.max())} LSB")
            frac = float(np.mean(diff > 0))
            if frac > 0.0002:
                raise AssertionError(f"GPU parity {name}: u8 flip rate {frac}")
        else:
            d = float(np.max(np.abs(cpu.astype(np.float64) - gpu.astype(np.float64))))
            if d > 1e-5:
                raise AssertionError(f"GPU parity {name}: max abs diff {d}")
        ok += 1
    return ok


# ---------------------------------------------------------------------------
# lifecycle
# ---------------------------------------------------------------------------

def get_bridge():
    """Load (once) and return the bridge, or None when native is off."""
    if _state["tried"]:
        return _state["bridge"]
    with _lock:
        if _state["tried"]:
            return _state["bridge"]
        _state["tried"] = True

        if os.environ.get("SPECTR_DISABLE_NATIVE", "0") == "1":
            print("[INFO] native processing disabled (SPECTR_DISABLE_NATIVE)")
            return None

        path = _dll_path()
        if not os.path.exists(path):
            print(f"[INFO] spectr_proc.dll not found ({path}) - numpy fallback")
            return None

        try:
            b = SpectrProcBridge(path)
            if b.dll.sp_version() != 2:
                raise RuntimeError(
                    f"incompatible spectr_proc ABI {b.dll.sp_version()} "
                    "(expected 2 - rebuild dll\\build_proc_dll.bat)")
            n = _selftest(b)
            _state["bridge"] = b
            print(f"[OK] native processing loaded CPU ({n} parity checks): {path}")
            return b
        except Exception as e:
            _state["bridge"] = None
            if os.environ.get("SPECTR_PROC_STRICT", "0") == "1":
                raise
            print(f"[WARN] native processing unavailable, numpy fallback: {e}")
            return None


def native_enabled() -> bool:
    return get_bridge() is not None


def set_backend(name: str) -> str:
    """Application entry point for the processing_backend setting.
    Returns the ACTIVE backend ("cpu"/"gpu")."""
    b = get_bridge()
    if b is None:
        return "numpy"
    return b.set_backend(name)


def active_backend() -> str:
    b = get_bridge()
    if b is None:
        return "numpy"
    return b.active_backend()


def backend_info() -> str:
    b = get_bridge()
    if b is None:
        return "NumPy (fallback)"
    return b.backend_info()


def disable_native(reason: str):
    """Force the numpy fallback (called by the app if a runtime check fails)."""
    with _lock:
        if _state["bridge"] is not None:
            print(f"[WARN] native processing disabled at runtime: {reason}")
        _state["bridge"] = None
        _state["tried"] = True
