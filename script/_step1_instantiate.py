"""Step 1 validation: fully construct GPUCaptureApp (real __init__) and verify
the __init__ -> bootstrap.build -> app_state.* chain produced all expected state.

Run:  python _step1_instantiate.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import tkinter as tk

import main

root = tk.Tk()
app = main.GPUCaptureApp(root)
root.update_idletasks()

# State that the __init__ chain MUST have produced (all non-None)
must_exist = [
    "colors", "bridge", "processor",                 # init_core_state
    "global_calibration", "stream1_enabled", "target_w",   # init_stream1_vars
    "restart", "senders", "wled", "wled_devices", "settings_store",  # init_managers
    "capture_settings", "stream_controller",                        # init_managers (3c/4a)
    "power", "power_limit", "overheat", "thermal",   # init_power_and_thermal_state
    "monitors", "active_stream", "capture2_queue",   # init_stream2_state
    "current_protocol", "ddp_manager1", "hdr_tonemap_mode",  # init_protocol_lut
    "stream1_vars", "stream2_vars", "capture_queue", "ddp_queue", "pq_values",  # init_input_vars
    "custom_gamma",                                   # init_custom_gamma
    "pq_curves", "lut_manager", "pq_values_r", "pq_values_r1",  # init_wave3
]
missing = [a for a in must_exist if getattr(app, a, None) is None]
assert not missing, "MISSING STATE after __init__: %s" % missing

print("INSTANTIATION OK: %d/%d key state attributes present" % (len(must_exist), len(must_exist)))
print("  senders keys     :", sorted(app.senders.keys()))
print("  pq_values len    :", len(app.pq_values))
print("  pq_values_r len  :", len(app.pq_values_r))
print("  monitor_list size:", len(app.monitor_list))
print("  WLED_DEVICES obj is app.WLED_DEVICES:", app.WLED_DEVICES is main.WLED_DEVICES)

root.destroy()
os._exit(0)
