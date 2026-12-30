"""
WLED device state — per-module send modes (LIVE/PAUSE/OFF), stream toggling,
mapping loading and master-mapping rebuild.

Extracted from main.py (refactoring wave 3):
  - rebuild_master_mapping     -> WLEDDeviceManager.rebuild_master_mapping
  - toggle_stream              -> WLEDDeviceManager.toggle_stream
  - cycle_dev_mode             -> WLEDDeviceManager.cycle_dev_mode
  - set_dev_mode               -> WLEDDeviceManager.set_dev_mode
  - _update_sacn_managers      -> WLEDDeviceManager.update_sacn_managers
  - load_mapping_for_device    -> WLEDDeviceManager.load_mapping_for_device
  - load_mapping_file          -> module-level helper (same dialog + parser)

The manager keeps a reference to the app object and the shared WLED device
list (the SAME list object as main.WLED_DEVICES), delegating every UI /
pipeline operation back to the app (update_wled_list, _push_off_color,
_update_dev_power, _rebuild_thermal, ...).
"""

import os
import sys

# Make sibling modules importable regardless of the current working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.dialogs import open_file_dialog
from mapping import master_mapping
from network.wled_manager import restore_wled, set_wled_ddp_mode

# E1.31 sACN registry — the same optional import main.py performs; the
# DEVICE_MODES dict is process-global, so both sides share one registry.
try:
    from network.e131_controller import DEVICE_MODES as sacn_device_modes
    HAS_SACN = True
except ImportError:
    sacn_device_modes = {}
    HAS_SACN = False


def load_mapping_file(path=None):
    """Load mapping file from dialog window with topmost priority.

    Qt shell mode passes an explicit `path` (native QFileDialog picked by
    the bridge) and skips the Tk dialog entirely.
    """
    if path is None:
        path = open_file_dialog(None, "open", title="Select Mapping File", filetypes=[("Text files", "*.txt")])
    if not path:
        return None

    mapping = []

    with open(path) as f:
        for line in f:
            if ":" not in line:
                continue
            _, coords = line.split(":")
            r, c = coords.strip().split(",")
            mapping.append((int(r), int(c)))

    return mapping


class WLEDDeviceManager:
    """Owns the per-device send-mode state and the master-mapping rebuild.

    Lives alongside the app — all device dicts, sACN managers and pipeline
    state stay on the app side, this object only moves the logic out of
    main.py (see main.py docstrings for the original behavior).
    """

    def __init__(self, app, devices):
        self.app = app
        # Shared device registry: the SAME list object as main.WLED_DEVICES
        # (append/pop/clear on either side is visible to both)
        self.devices = devices

    # =========================
    # MASTER MAPPING
    # =========================
    def rebuild_master_mapping(self):
        """Rebuild master mapping (math in master_mapping.build_master_mapping)."""
        app = self.app

        # Mirror reads (_tkget): this runs on the restart worker after a
        # DLL restart, where direct Tk .get() blocks ~1.1s each and raises
        # while Qt owns the event loop (Tk mainloop parked).
        built = master_mapping.build_master_mapping(
            self.devices,
            app._tkget(app.target_w, 0, retries=10),
            app._tkget(app.target_h, 0, retries=10),
            app._tkget(app.target2_w, 0, retries=10),
            app._tkget(app.target2_h, 0, retries=10),
        )

        app.device_slices = built["slices1"]
        app.device_slices2 = built["slices2"]
        app.exp_pixel_indices = built["pixel_indices1"]
        app.exp_led_indices = built["led_indices1"]
        app.exp_pixel_indices2 = built["pixel_indices2"]
        app.exp_led_indices2 = built["led_indices2"]

        print(f"[OK] Devices S1: {len(app.device_slices)} | S2: {len(app.device_slices2)}")

        app.streaming_enabled = built["streaming_enabled"]
        app.streaming2_enabled = built["streaming2_enabled"]

        # If no WLED modules are left in a stream, reset its power to 0
        # (otherwise the last calculated value would stay visible forever)
        if not app.streaming_enabled:
            app.led_power_s1 = app._zero_led_power(1)
            app._update_dev_power(1, None)
        if not app.streaming2_enabled:
            app.led_power_s2 = app._zero_led_power(2)
            app._update_dev_power(2, None)

        # Rebuild per-module send mode registry from the device list
        app.dev_modes = {d["ip"]: d.get("mode", "stream") for d in self.devices}
        if HAS_SACN:
            for ip, m in app.dev_modes.items():
                sacn_device_modes[ip] = m

        # Refresh online-LED masks for power calculation
        app._refresh_online_masks()

        # Rebuild thermal models with the new LED positions after mapping
        for s in (1, 2):
            app._rebuild_thermal(s)

    # =========================
    # STREAM TOGGLING
    # =========================
    def toggle_stream(self, index: int):
        """Toggle stream for device."""
        dev = self.devices[index]

        dev["stream"] = 2 if dev["stream"] == 1 else 1

        self.rebuild_master_mapping()
        self.app.update_wled_list()

        # Button states are now managed per-device in update_wled_list()

    # =========================
    # PER-MODULE SEND MODE (LIVE / PAUSE / OFF)
    # =========================
    def cycle_dev_mode(self, dev):
        """Cycle module mode: LIVE (stream) -> PAUSE (last frame) -> OFF (no live)."""
        order = ("stream", "pause", "off")
        cur = dev.get("mode", "stream")
        if cur not in order:
            cur = "stream"
        new = order[(order.index(cur) + 1) % len(order)]
        self.set_dev_mode(dev, new)
        self.app.update_wled_list()

    def set_dev_mode(self, dev, mode):
        """Apply a send mode to one WLED module.

        stream - live mode: new frames are sent to this module;
        pause  - sending to this module is suspended, the WLED keeps
                 displaying the last received frame;
        off    - live mode is disabled on the WLED (live: False).
        """
        app = self.app
        ip = dev["ip"]
        if not ip:
            return

        if mode not in ("stream", "pause", "off"):
            mode = "stream"

        dev["mode"] = mode
        app.dev_modes[ip] = mode
        if HAS_SACN:
            sacn_device_modes[ip] = mode

        try:
            if mode == "off":
                # Disable live mode on the WLED (broadcast stopped)
                restore_wled(ip)
                # Apply the module's stored OFF-mode color (real-time push)
                app._push_off_color(ip)
            elif mode == "stream" and dev["mapping"]:
                # Re-enable live mode (WLED will show the last received frame)
                set_wled_ddp_mode(ip, keep_last_frame=True)
            # "pause": WLED stays in live mode, simply stops receiving new data
        except Exception as e:
            print(f"[WARN] Failed to apply mode '{mode}' to WLED {ip}: {e}")

        print(f"[INFO] Module {ip} mode: {mode}")

    # =========================
    # E1.31 sACN MANAGERS
    # =========================
    def update_sacn_managers(self):
        """Update E1.31 stream managers with current device mappings."""
        app = self.app
        # Rebuild mapping first to get latest state
        self.rebuild_master_mapping()

        if app.sacn_manager1:
            app.sacn_manager1.devices.clear()
            for dev in app.device_slices:
                app.sacn_manager1.add_device(
                    ip=dev["ip"],
                    start=dev["start"],
                    end=dev["end"],
                    stream=1
                )

        if app.sacn_manager2:
            app.sacn_manager2.devices.clear()
            for dev in app.device_slices2:
                app.sacn_manager2.add_device(
                    ip=dev["ip"],
                    start=dev["start"],
                    end=dev["end"],
                    stream=2
                )

        # Sync per-module send modes into the sACN registry
        if HAS_SACN:
            for d in self.devices:
                sacn_device_modes[d["ip"]] = d.get("mode", "stream")

    # =========================
    # MAPPING LOADING
    # =========================
    def load_mapping_for_device(self, index: int, path=None):
        """Load mapping for device and switch to DDP mode if not already in it.

        `path` (Qt shell mode): pre-picked mapping file from the native
        QFileDialog; omitted (Tk) opens the shared file dialog instead.
        """
        app = self.app
        if index >= len(self.devices):
            return

        mapping = load_mapping_file(path)
        if mapping is None:
            return

        dev = self.devices[index]

        dev["mapping"] = mapping
        dev["length"] = len(mapping)

        self.rebuild_master_mapping()
        app.update_wled_list()

        # Switch WLED to live mode (accepts external input via DDP or sACN),
        # EXCEPT when the module is in OFF mode — then keep live disabled and
        # simply re-send the stored color to the WLED via the JSON API.
        ip = dev["ip"]
        if ip:
            if dev.get("mode", "stream") == "off":
                # OFF: disable live mode + re-apply the module's stored color
                restore_wled(ip)
                app._push_off_color(ip)
                print(f"[OK] Mapping loaded for {ip} ({len(mapping)} LEDs) - "
                      f"OFF mode, stored color re-sent via API")
            else:
                set_wled_ddp_mode(ip, keep_last_frame=True)
                print(f"[OK] Mapping loaded for {ip} ({len(mapping)} LEDs) - live mode ON")

        # CRITICAL FIX: If E1.31 sACN protocol is active, update the sACN managers
        # so the new device is included in sACN send loops.
        # Without this, the new device won't receive any frames from sACN loops,
        # resulting in black pixels until protocol is toggled.
        if app.current_protocol.get() == "E1.31":
            self.update_sacn_managers()
            print(f"[OK] E1.31 sACN managers updated with new device {ip}")
