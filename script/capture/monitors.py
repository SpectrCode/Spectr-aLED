"""
Connected-monitor enumeration (Win32 API).

Extracted from main.py (refactor wave 1) - behavior is unchanged.
"""

import ctypes
from ctypes import wintypes


def get_monitors_info():
    """Get information about connected monitors"""
    user32 = ctypes.windll.user32

    monitors = []

    class MONITORINFOEX(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
            ("szDevice", wintypes.WCHAR * 32)
        ]

    def monitor_enum_proc(hMonitor, hdcMonitor, lprcMonitor, dwData):
        info = MONITORINFOEX()
        info.cbSize = ctypes.sizeof(info)

        user32.GetMonitorInfoW(hMonitor, ctypes.byref(info))

        width = info.rcMonitor.right - info.rcMonitor.left
        height = info.rcMonitor.bottom - info.rcMonitor.top

        name = info.szDevice

        monitors.append({
            "name": name,
            "width": width,
            "height": height
        })

        return True

    MonitorEnumProc = ctypes.WINFUNCTYPE(
        ctypes.c_int,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.POINTER(wintypes.RECT),
        ctypes.c_double
    )

    user32.EnumDisplayMonitors(
        0, 0, MonitorEnumProc(monitor_enum_proc), 0
    )

    return monitors
