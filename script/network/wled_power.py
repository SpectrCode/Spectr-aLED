"""WLED per-module power and online masks (refactoring step 2).

Logic extracted from main.GPUCaptureApp:
  * _update_dev_power      -> WLEDPower.update
  * _merge_dev_power       -> WLEDPower.merge
  * _mode_adjusted_rgb     -> WLEDPower.mode_adjusted_rgb
                              (the math itself already lives in
                               processing.mode_adjusted_rgb; this method is
                               the app-side adapter that resolves the shared
                               state: WLED_DEVICES, frozen PAUSE snapshots,
                               OFF colors)
  * _refresh_online_masks  -> WLEDPower.refresh_online_masks

IMPORTANT: all runtime state intentionally stays on the app object
(app.wled_dev_power, app._wled_dev_power_streams, app.online_mask1/2,
app._dev_frozen_rgb, app._dev_frozen_streams) — external modules
(led_settings_window.py, stream_processor.py, thermal_panel.py) read/write
these attributes directly, so the controller owns the logic, not the state
(the same convention as power_manager.py).

The manager keeps a reference to the app object and the shared WLED device
list (the SAME list object as main.WLED_DEVICES).
"""

import numpy as np
from image import processing


class WLEDPower:
    """Owns the per-module WLED power calculation and the online-LED masks.

    Lives alongside the app — all device dicts and pipeline state stay on the
    app side, this object only moves the logic out of main.py (see main.py
    docstrings for the original behavior).
    """

    def __init__(self, app, devices):
        self.app = app
        # Shared device registry: the SAME list object as main.WLED_DEVICES
        # (append/pop/clear on either side is visible to both)
        self.devices = devices

    # =========================
    # PER-MODULE POWER
    # =========================
    def update(self, stream: int, mapped_rgb_full):
        """Реальное потребление каждого WLED-модуля по яркости кристаллов
        после маппинга (то же _compute_led_power, что и в Power-панели).

        mapped_rgb_full — (N_LEDS, 3) float 0.0-1.0 в порядке master-mapping
        (без online-маски), либо None — обнулить модули этого стрима.
        """
        app = self.app
        res = None  # None => keep the last known values (frame not applicable)
        if mapped_rgb_full is None:
            res = {}  # explicit reset for this stream
        elif len(mapped_rgb_full) > 0:
            # Порядок строк = порядок WLED_DEVICES с маппингом в этом стриме
            total = sum(len(dev["mapping"]) for dev in self.devices
                        if dev["mapping"] and dev["stream"] == stream)
            if total == len(mapped_rgb_full):
                res = {}
                pos = 0
                for dev in self.devices:
                    if dev["mapping"] and dev["stream"] == stream:
                        n = len(dev["mapping"])
                        if dev["online"]:
                            p = app._compute_led_power(
                                mapped_rgb_full[pos:pos + n], stream
                            )
                            res[dev["ip"]] = {
                                "current_ma": float(p["current_ma"]),
                                "power_w": float(p["power_w"]),
                            }
                        pos += n
        if res is not None:
            # Store the merged dict back on the app: the app is the single
            # source of truth for app.wled_dev_power. Merging an empty dict
            # clears this stream's entries (reset / all devices offline);
            # a mismatched frame is skipped to keep the last known values.
            app.wled_dev_power = self.merge(stream, res)

    def merge(self, stream: int, new_values: dict) -> dict:
        """Слить обновление wled_dev_power для одного стрима.

        Entries owned by other streams are preserved; entries of this stream
        that are absent from new_values (device offline / no mapping) are
        dropped.
        """
        app = self.app
        cur = dict(app.wled_dev_power)
        if not hasattr(app, "_wled_dev_power_streams"):
            app._wled_dev_power_streams = {}
        for ip in [ip for ip, s in app._wled_dev_power_streams.items() if s == stream]:
            cur.pop(ip, None)
        for ip, v in new_values.items():
            cur[ip] = v
            app._wled_dev_power_streams[ip] = stream
        return cur

    # =========================
    # MODE-ADJUSTED RGB (PAUSE / OFF snapshots)
    # =========================
    def mode_adjusted_rgb(self, mapped_rgb, stream: int) -> np.ndarray:
        """Build the per-LED brightness array (N, 3) float 0.0-1.0
        (master-mapping order) taking the per-module send mode of every WLED
        into account (LIVE / PAUSE / OFF).

        The logic lives in processing.mode_adjusted_rgb (see processing.py);
        this adapter only resolves the shared state and the OFF colors.
        """
        app = self.app
        frozen = app._dev_frozen_rgb

        return processing.mode_adjusted_rgb(
            mapped_rgb, stream,
            devices=self.devices,
            frozen_rgb=frozen,
            frozen_streams=app._dev_frozen_streams,
            off_color_fn=app._get_off_color,
        )

    # =========================
    # ONLINE MASKS
    # =========================
    def refresh_online_masks(self):
        """
        Rebuild boolean masks of ONLINE WLED device LEDs, aligned to the rows of
        exp_pixel_indices / exp_pixel_indices2 (same order as rebuild_master_mapping).
        Used to calculate power only for devices currently shown as Online in the status list.
        """
        app = self.app
        for stream, idx_attr, mask_attr in ((1, "exp_pixel_indices", "online_mask1"),
                                            (2, "exp_pixel_indices2", "online_mask2")):
            idx = getattr(app, idx_attr, None)
            if idx is None or len(idx) == 0:
                setattr(app, mask_attr, None)
                continue

            # Same order as rebuild_master_mapping: concatenated mappings of this stream's devices
            total = sum(len(dev["mapping"]) for dev in self.devices
                        if dev["mapping"] and dev["stream"] == stream)
            if total != len(idx):
                # Index array structure differs (e.g. some coords filtered out) - count all LEDs to be safe
                setattr(app, mask_attr, np.ones(len(idx), dtype=bool))
                continue

            mask = np.zeros(len(idx), dtype=bool)
            pos = 0
            for dev in self.devices:
                if dev["mapping"] and dev["stream"] == stream:
                    n = len(dev["mapping"])
                    if dev["online"]:
                        mask[pos:pos + n] = True
                    pos += n
            setattr(app, mask_attr, mask)

