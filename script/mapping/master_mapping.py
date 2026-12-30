"""Master mapping builder (wave 2 of the main.py refactoring).

`build_master_mapping` is the pure math part of
GPUCaptureApp.rebuild_master_mapping: split WLED devices into per-stream
mappings, filter coordinates inside the target resolution and build the
pixel/LED index arrays. No Tk, no app state - everything is passed in and
returned as data, so it can be unit-tested without a GUI.
"""

import numpy as np


def _build_stream_indices(mappings, h: int, w: int):
    """Filter mapping coordinates inside the (h, w) frame and build the
    index arrays.

    Returns (pixel_indices, led_indices); both None when there is nothing
    valid in this stream.
    """
    if not mappings:
        return None, None

    coords = np.array(mappings, dtype=np.int32)

    mask = (
        (coords[:, 0] >= 0) &
        (coords[:, 0] < h) &
        (coords[:, 1] >= 0) &
        (coords[:, 1] < w)
    )

    coords = coords[mask]

    if len(coords):
        return coords[:, 0] * w + coords[:, 1], np.arange(len(coords), dtype=np.int32)

    return None, None


def build_master_mapping(devices, w1: int, h1: int, w2: int, h2: int) -> dict:
    """Build the master mapping data for both streams.

    Args:
        devices: list of WLED device dicts
                 (mapping, length, stream, ip, protocol, ...)
        w1, h1:  Stream 1 target resolution (read from the GUI)
        w2, h2:  Stream 2 target resolution (read from the GUI)

    Returns a dict with:
        slices1 / slices2:         per-device slice descriptors
        pixel_indices1/2:          flat pixel index arrays or None
        led_indices1/2:            LED index arrays or None
        streaming_enabled:         bool (Stream 1 has modules)
        streaming2_enabled:        bool (Stream 2 has modules)
    """
    slices1, slices2 = [], []
    mapping1, mapping2 = [], []

    # Split mapping by streams
    for dev in devices:
        if not dev["mapping"]:
            continue

        if dev["stream"] == 1:
            target_mapping = mapping1
            target_slices = slices1
        else:
            target_mapping = mapping2
            target_slices = slices2

        start = len(target_mapping)

        target_mapping.extend(dev["mapping"])

        target_slices.append({
            "ip": dev["ip"],
            "start": start,
            "end": start + dev["length"],
            "protocol": dev["protocol"],  # Per-device protocol
        })

    # Pixel / LED index arrays per stream
    pixel_indices1, led_indices1 = _build_stream_indices(mapping1, h1, w1)
    pixel_indices2, led_indices2 = _build_stream_indices(mapping2, h2, w2)

    return {
        "slices1": slices1,
        "slices2": slices2,
        "pixel_indices1": pixel_indices1,
        "led_indices1": led_indices1,
        "pixel_indices2": pixel_indices2,
        "led_indices2": led_indices2,
        "streaming_enabled": len(slices1) > 0,
        "streaming2_enabled": len(slices2) > 0,
    }
