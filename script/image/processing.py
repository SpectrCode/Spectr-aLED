"""
Pure image-processing math for the Spectr-aLED pipeline (no Tk, no app state).

Step 1 of the main.py refactoring: every function that used to live inside
GPUCaptureApp but only needs (tensor, parameters) now lives here, so it can
be unit-tested without a GUI and reused by other modules.

All functions take explicit parameters and return new arrays. Nothing in this
module touches Tk variables, the capture DLL or the network.

Naming note: functions here are parameterized (no self); the GPUCaptureApp
methods in main.py are now thin adapters that resolve the per-stream Tk state
and call into this module.
"""

import numpy as np
from image.image_processor import (
    apply_custom_gamma,
    apply_lut_generic,
    apply_shadow_bias_to_curve,
    generate_pq_exponential,
)
from image.image_processor import _interp_pipe, _proc

# ===========================
# PQ CURVES
# ===========================

def build_pq_base_curve(points: int, strength: float, bias: float = 0.0) -> np.ndarray:
    """Exponential PQ base curve (0..1) with shadow bias applied (pure math).

    Equivalent to: apply_shadow_bias_to_curve(generate_pq_exponential(strength, points), bias)
    """
    base = generate_pq_exponential(strength=strength, points=points)
    return apply_shadow_bias_to_curve(base, bias)


def build_pq_curves(pq_points: int,
                    strength1: float, bias1: float,
                    strength_mono1: float, bias_mono1: float,
                    strength2: float, bias2: float,
                    strength_mono2: float, bias_mono2: float) -> dict:
    """Build the 4 base PQ curves used by rebuild_pq_curve():

    "rgb1" / "mono1" - Stream 1 (RGB base and the independent Mono curve)
    "rgb2" / "mono2" - Stream 2
    """
    return {
        "rgb1": build_pq_base_curve(pq_points, strength1, bias1),
        "mono1": build_pq_base_curve(pq_points, strength_mono1, bias_mono1),
        "rgb2": build_pq_base_curve(pq_points, strength2, bias2),
        "mono2": build_pq_base_curve(pq_points, strength_mono2, bias_mono2),
    }


def apply_pq_curves(hdr_tensor: np.ndarray,
                    pq_nits: np.ndarray,
                    mode: str,
                    mono: np.ndarray,
                    values_r: np.ndarray,
                    values_g: np.ndarray,
                    values_b: np.ndarray) -> np.ndarray:
    """Apply a per-stream PQ curve set to an HDR tensor (values in 0.0-1.0).

    mode "rgb" (Mono): the independent mono curve is applied to all channels.
    mode "separate": per-channel R/G/B curves are applied
    (output channel order is B, G, R - WLED/CUDA convention).
    """
    pb = _proc()
    if pb is not None:
        try:
            return pb.pq_apply(hdr_tensor, pq_nits, "rgb" if mode == "rgb" else "separate",
                               mono, values_r, values_g, values_b)
        except Exception:
            pass  # fall through to the numpy implementation

    x = np.clip(hdr_tensor * 80.0, 0.0, 10000.0)

    if mode == "rgb":
        # Mono mode - use the independent mono curve for all channels
        y = _interp_pipe(x, pq_nits, mono)
        return y.astype(np.float32)

    # Separate RGB mode
    out = np.empty_like(hdr_tensor, dtype=np.float32)
    out[..., 0] = _interp_pipe(x[..., 0], pq_nits, values_b)  # B
    out[..., 1] = _interp_pipe(x[..., 1], pq_nits, values_g)  # G
    out[..., 2] = _interp_pipe(x[..., 2], pq_nits, values_r)  # R

    return out.astype(np.float32)


# ===========================
# TONEMAP
# ===========================

def tone_map_clip_gamma(tensor: np.ndarray,
                        clip_nits: float,
                        gamma: float,
                        gamma_enabled: bool) -> np.ndarray:
    """Non-PQ branch of the physical linear tone map: clip to nits + optional gamma."""
    pb = _proc()
    if pb is not None and tensor.dtype == np.float32:
        try:
            return pb.tonemap_clip_gamma(tensor, clip_nits, gamma, gamma_enabled)
        except Exception:
            pass  # fall through to the numpy implementation

    tensor_nits = tensor * 80.0
    tensor_nits = np.clip(tensor_nits, 0.0, clip_nits)

    normalized = tensor_nits / clip_nits

    if gamma_enabled:
        mapped = np.power(normalized, 1.0 / gamma)
    else:
        mapped = normalized

    return mapped


# ===========================
# CUSTOM GAMMA
# ===========================

def apply_custom_gamma_curves(tensor: np.ndarray,
                              mode: str,
                              mono: np.ndarray,
                              values_r: np.ndarray,
                              values_g: np.ndarray,
                              values_b: np.ndarray) -> np.ndarray:
    """Apply 64-point custom gamma curves (values in 0-255 scale).

    mode "rgb" (mono curve): a single curve is applied to all channels
    (independent from the separate R/G/B curves).
    mode "separate": per-channel 64-point curves R/G/B.
    """
    if mode == "rgb":
        # Use the independent mono curve for all channels
        return apply_custom_gamma(tensor, mono, gamma_mode="rgb")

    return apply_custom_gamma(
        tensor,
        None,
        gamma_mode="separate",
        gamma_sdr_r=values_r,
        gamma_sdr_g=values_g,
        gamma_sdr_b=values_b
    )


# ===========================
# LUT
# ===========================

def apply_calibration_lut(frame: np.ndarray, lut: np.ndarray) -> np.ndarray:
    """Trilinear apply of a 3D calibration LUT to a [H, W, 3] frame (0.0-1.0).

    NOTE: image_processor.apply_lut_generic() implements exactly this
    algorithm (with the cache-optimized path when cache_optimizer is
    available), so it is reused instead of duplicating the trilinear math.
    """
    return apply_lut_generic(frame, lut)


def parse_cube_lut(path: str) -> np.ndarray:
    """Parse an Iridas .cube LUT file.

    Returns (size, size, size, 3) float32 array with channels flipped
    to BGR (RGB to BGR, same convention as .npy LUTs in the app).
    """
    size = 0
    data = []

    with open(path) as f:
        for line in f:
            line = line.strip()

            if not line or line.startswith("#"):
                continue

            if "LUT_3D_SIZE" in line:
                size = int(line.split()[-1])
                continue

            parts = line.split()
            if len(parts) == 3:
                data.append([float(x) for x in parts])

    if size == 0:
        raise ValueError("LUT_3D_SIZE not found")

    lut = np.array(data, dtype=np.float32)

    if lut.shape[0] != size ** 3:
        raise ValueError("Invalid LUT size")

    lut = lut.reshape((size, size, size, 3))
    lut = lut[..., ::-1]  # RGB to BGR

    return lut


def interpolate_lut(lut: np.ndarray, target_size: int = 256) -> np.ndarray:
    """Interpolate an N^3 LUT to target_size^3 (trilinear, fully vectorized).

    Returns the input unchanged when it already matches target_size.
    """
    old_size = lut.shape[0]
    if old_size == target_size:
        return lut

    # Create normalized coordinate grid for all points in the new LUT
    grid = np.linspace(0.0, 1.0, target_size, dtype=np.float32)
    coords = np.meshgrid(grid, grid, grid, indexing='ij')
    # Stack as [R, G, B] to match frame format expected by apply_lut_generic
    frame = np.stack([coords[0], coords[1], coords[2]], axis=-1).astype(np.float32)

    # Trilinear interpolation via the shared LUT apply path
    return apply_lut_generic(frame, lut)


# ===========================
# WLED SEND MODES (per-module LIVE / PAUSE / OFF)
# ===========================

def mode_adjusted_rgb(mapped_rgb, stream, devices,
                      frozen_rgb, frozen_streams,
                      off_color_fn) -> np.ndarray:
    """Build the per-LED brightness array (N, 3) float 0.0-1.0 (master-mapping
    order) taking the per-module send mode of every WLED into account:

      - "stream" (LIVE): the live frame for this module's crystals;
      - "pause"  (PAUSE): the frozen last frame - a snapshot of this module's
        crystals taken on the first frame after the module was paused
        (the WLED keeps displaying exactly this frame);
      - "off"    (OFF):  the color selected in the per-module color picker
        (off_color_fn) on all crystals.

    Arguments:
        mapped_rgb:      (N, 3) or (3*N,) frame rows of the stream's modules,
                         in master-mapping order (values in 0.0-1.0)
        stream:          1 or 2
        devices:         list of WLED device dicts (ip, mapping, stream, mode)
        frozen_rgb:      {ip: snapshot ndarray} PAUSE snapshots (mutated in place)
        frozen_streams:  {ip: stream} owner stream of each snapshot (mutated in place)
        off_color_fn:    callable(ip) -> (r, g, b) 0-255 OFF color
                         (the stored color is ALREADY the final displayed color,
                         i.e. base x bri / 255 - do not apply "bri" again)

    The result feeds the per-module power (wled_dev_power), the global
    Power-panel value (led_power_sN) and the Temp Map (thermal_frame_sN).
    """
    out = np.asarray(mapped_rgb, dtype=np.float32)
    if out.ndim == 1:
        out = out.reshape(-1, 3)
    out = out.copy()

    pos = 0
    current_ips = set()
    for dev in devices:
        if not dev["mapping"] or dev.get("stream", 1) != stream:
            continue
        ip = dev.get("ip")
        n = len(dev["mapping"])
        rows = out[pos:pos + n]
        mode = dev.get("mode", "stream")
        if ip is not None:
            current_ips.add(ip)
        if mode == "off":
            # OFF: IC (MCU) draw + the color selected in the per-module color
            # picker (kept instead of black; 10/10/10 only if never set).
            # The separate "bri" must NOT be applied again - doing so dimmed
            # the estimate twice and under-reported the crystals' consumption
            # at low brightness.
            if rows.size:
                # col is (r, g, b[, bri]) 0-255 — RGB order from the picker,
                # while the frame rows are in the internal BGR order
                # (channel 0 = Blue, 2 = Red): map accordingly, so the
                # power / thermal estimates use the right crystal per channel.
                col = off_color_fn(ip)
                rows[:, 0] = col[2] / 255.0
                rows[:, 1] = col[1] / 255.0
                rows[:, 2] = col[0] / 255.0
        elif mode == "pause" and ip is not None:
            # PAUSE: keep the last frame the WLED is frozen on
            snap = frozen_rgb.get(ip)
            if snap is None or snap.shape[0] != n:
                snap = rows.copy()
                frozen_rgb[ip] = snap
            if rows.size:
                rows[:] = snap
            frozen_streams[ip] = stream
        else:
            # LIVE: a stale snapshot is no longer needed
            if ip in frozen_rgb:
                frozen_rgb.pop(ip, None)
        pos += n

    # Drop snapshots of modules that no longer belong to this stream
    # (removed from the list or moved to the other stream)
    for ip in [ip for ip, s in frozen_streams.items()
               if s == stream and ip not in current_ips]:
        frozen_rgb.pop(ip, None)
        frozen_streams.pop(ip, None)
    return out
