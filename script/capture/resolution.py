"""Resolution / aspect-ratio math (refactoring wave 1).

Pure functions extracted from GPUCaptureApp:
  * parse_ratio
  * compute_aspect_adjusted

The Tk-side parts (reading monitor_index / input variables) stay in
GPUCaptureApp; only the math lives here so it can be unit-tested.
"""


def parse_ratio(s: str) -> tuple:
    """Parse aspect ratio ("16:9" -> (16.0, 9.0))"""
    w, h = s.split(":")
    return float(w), float(h)


def compute_aspect_adjusted(w: int, h: int, target_ratio: tuple,
                            monitor_ratio: float) -> tuple:
    """Compute resolution with aspect ratio adjustment.

    Args:
        w, h:          Requested resolution
        target_ratio:  Target ratio (tw, th), e.g. (16, 9)
        monitor_ratio: width/height of the selected monitor
    """
    target = target_ratio[0] / target_ratio[1]

    if monitor_ratio > target:
        # Монитор шире целевого
        new_w = int((w / target) * monitor_ratio)
        new_h = h
    else:
        # Монитор выше целевого
        new_w = w
        new_h = int((h * target) / monitor_ratio)

    return max(1, new_w), max(1, new_h)
