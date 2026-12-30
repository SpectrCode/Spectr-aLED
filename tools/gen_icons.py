"""Generate the app icon set (roadmap F1.4 / 4.2).

24x24, stroke 1.8, round caps/joins, WHITE strokes on transparent: AppIcon.qml
colorizes at runtime via MultiEffect (ColorizeThenMultiply), which preserves
anti-aliasing. Zero emoji in the UI (C4) — every glyph here replaces an emoji
from the Tk inventory.

Usage: python tools/gen_icons.py [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = ROOT / "script" / "backends" / "qt" / "qml" / "icons"

S = 'stroke="#ffffff" stroke-width="1.8" fill="none" ' \
    'stroke-linecap="round" stroke-linejoin="round"'

# Lighter-weight variants: window chrome and small action glyphs render at
# 15-20px, where the default 1.8 stroke looks bold next to the rest of the
# UI. Same round geometry, thinner optical weight (unified style).
def light(markup: str) -> str:
    return f'<g stroke-width="1.5">{markup}</g>'

# name -> (tags, markup)
ICONS: dict[str, tuple[str, str]] = {
    # core actions
    "camera": ("capture", '<path d="M4 8h3l1.6-2h6.8L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.4"/>'),
    "bolt": ("power", '<path d="M13 3 5 13.5h5.5L11 21l8-10.5h-5.5z"/>'),
    "sliders": ("settings", '<path d="M4 7h8M16 7h4M4 17h4M12 17h8"/><circle cx="14" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>'),
    "palette": ("color", '<path d="M12 3a9 9 0 1 0 0 18c1.4 0 2-.9 2-1.8 0-1.6-1.2-1.9-1.2-3.2 0-.8.7-1.5 1.6-1.5H16a5 5 0 0 0 5-5c0-3.6-4-6.5-9-6.5z"/><circle cx="8" cy="10" r=".9" fill="#ffffff"/><circle cx="12" cy="7.5" r=".9" fill="#ffffff"/><circle cx="16" cy="10" r=".9" fill="#ffffff"/>'),
    "thermometer": ("thermal", '<path d="M10 4a2 2 0 0 1 4 0v9.3a4 4 0 1 1-4 0z"/><path d="M12 9v6"/>'),
    "grid": ("mapping", '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M4 10h16M4 15h16M10 4v16M15 4v16"/>'),
    "play": ("start", '<path d="M8 5.5v13l11-6.5z"/>'),
    "pause": ("stop", '<path d="M9 5v14M15 5v14"/>'),
    "scan": ("wled-scan", '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5A1.5 1.5 0 0 1 18.5 20H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16M4 12h16"/>'),
    "plus": ("add", '<path d="M12 5v14M5 12h14"/>'),
    "settings": ("settings2", '<circle cx="12" cy="12" r="3"/><path d="M12 2.8v3M12 18.2v3M2.8 12h3M18.2 12h3M5.5 5.5l2.1 2.1M16.4 16.4l2.1 2.1M18.5 5.5l-2.1 2.1M7.6 16.4l-2.1 2.1"/>'),
        "gear": ("gear", '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>'),
    "drop": ("lut-droplet", '<path d="M12 3.5s5.5 6.3 5.5 10.2a5.5 5.5 0 0 1-11 0C6.5 9.8 12 3.5 12 3.5z"/>'),
    "sun": ("brightness", '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5 5l1.6 1.6M17.4 17.4 19 19M19 5l-1.6 1.6M6.6 17.4 5 19"/>'),
    "contrast": ("contrast", '<circle cx="12" cy="12" r="8"/><path d="M12 4v16A8 8 0 0 1 12 4z" fill="#ffffff"/>'),
    "monitor": ("monitor", '<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M9 20.5h6M12 16.5v4"/>'),
    "wifi": ("wifi", '<path d="M4.5 9.5a10.6 10.6 0 0 1 15 0M7.5 12.5a6.5 6.5 0 0 1 9 0"/><circle cx="12" cy="16.4" r="1.1" fill="#ffffff"/>'),
    "power": ("power", '<path d="M12 3.5v7"/><path d="M6.9 6.9a7.1 7.1 0 1 0 10.2 0"/>'),
    "shield": ("protection", '<path d="M12 3l7 2.8v5.4c0 4.4-3 7.6-7 9.3-4-1.7-7-4.9-7-9.3V5.8z"/>'),
    "flame": ("overheat", '<path d="M12 3.5s5 4 5 8.9a5 5 0 0 1-10 0c0-1.9 1-3.6 2-4.4 0 1.4.7 2.5 1.7 2.5 1.3 0 1.3-2.7 1.3-7z"/><path d="M12 20.5a2.6 2.6 0 0 0 2.6-2.6c0-1.6-1.3-2.3-2.6-4.4-1.3 2.1-2.6 2.8-2.6 4.4A2.6 2.6 0 0 0 12 20.5z"/>'),
    "reset": ("reset", '<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3"/><path d="M4 4v4h4"/>'),
    "save": ("save", '<path d="M5 3.5h11L20.5 8v12.5h-15z"/><path d="M8.5 3.5V8h7M8.5 16h7v4.5h-7z"/>'),
    "folder": ("folder", '<path d="M3.5 6.5h6l2 2h9v11h-17z"/>'),
    "close": ("close", light('<path d="M6 6l12 12M18 6L6 18"/>')),
    "check": ("check", light('<path d="M4.5 12.5l5 5 10-10.5"/>')),
    "copy": ("copy", '<rect x="8.5" y="8.5" width="12" height="12" rx="2"/><path d="M4.5 15.5H4a.5.5 0 0 1-.5-.5V4a.5.5 0 0 1 .5-.5h11a.5.5 0 0 1 .5.5v.5"/>'),
    "refresh": ("refresh", '<path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 3.5V8h-4.5"/>'),
    "update": ("update", '<path d="M12 4v11"/><path d="M7.5 9.5 12 4.4l4.5 5.1"/><path d="M5 19.5h14"/>'),
    "gauge": ("fps", '<path d="M12 13.5l4-4"/><path d="M5.3 17.5a9 9 0 1 1 13.4 0"/><circle cx="12" cy="13.5" r="1.1" fill="#ffffff"/>'),
    "eye": ("preview", light('<path d="M2.5 12S6 6.5 12 6.5 21.5 12 21.5 12 18 17.5 12 17.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>')),
    "eye-off": ("preview-off", light('<path d="M4 4l16 16"/><path d="M9.7 5.3a10 10 0 0 1 2.3-.3c6 0 9.5 5.5 9.5 5.5a15.6 15.6 0 0 1-2.4 3M6.4 6.8A15.8 15.8 0 0 0 2.5 11.5s3.5 5.5 9.5 5.5c1 0 1.9-.1 2.7-.4"/><path d="M9.8 10.2a2.8 2.8 0 0 0 3.9 3.9"/>')),
    "info": ("info", '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5"/><circle cx="12" cy="7.5" r=".9" fill="#ffffff"/>'),
    "list": ("device-list", '<path d="M8.5 6.5h12M8.5 12h12M8.5 17.5h12M4 6.5h.5M4 12h.5M4 17.5h.5"/>'),
    "map-pin": ("location", '<path d="M12 21s6.5-6 6.5-10.5a6.5 6.5 0 0 0-13 0C5.5 15 12 21 12 21z"/><circle cx="12" cy="10.5" r="2.4"/>'),
    "cpu": ("engine", '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>'),
    "wave": ("signal", '<path d="M3 12c2.4 0 2.4-6 4.8-6s2.4 12 4.8 12 2.4-6 4.8-6 2.1 3 3.6 3"/>'),
    "hdr": ("hdr", '<circle cx="12" cy="12" r="3"/><path d="M12 7.4L12 3.4M12 16.6L12 20.6M7.4 12L3.4 12M16.6 12L20.6 12M15.25 8.75L18.08 5.92M8.75 8.75L5.92 5.92M15.25 15.25L18.08 18.08M8.75 15.25L5.92 18.08"/>'),
    "sdr": ("sdr", '<circle cx="12" cy="12" r="5"/><path d="M12 5.8L12 3.4M12 18.2L12 20.6M5.8 12L3.4 12M18.2 12L20.6 12"/>'),
    "gauge-high": ("metrics", '<path d="M12 13.5 15 9"/><path d="M4.5 18.5a9.5 9.5 0 1 1 15 0"/><path d="M4.8 14.6 3.6 14M19.2 14.6l1.2-.6M12 4.5v-1.2"/>'),
    "terminal": ("log", '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M7 9.5l3.5 3L7 16M12.5 16h4.5"/>'),
    "download": ("download", '<path d="M12 4v10.5"/><path d="M7.5 10.5 12 15l4.5-4.5"/><path d="M5 19.5h14"/>'),
    "external": ("float", '<path d="M13.5 4.5H20v6.5M20 4.5 12 12.5"/><rect x="4.5" y="9" width="10.5" height="10.5" rx="2"/>'),
    # planet with a tilted ring: the ring dives behind the disk at the top
    # (single open arc, flags large=1 sweep=0 on rx=9.2 ry=3 rot=-20 centered
    # at 12,12; endpoints solved at the circle intersection, r=4.9)
    "planet": ("wled-web", '<circle cx="12" cy="12" r="4.9"/><path d="M7.23 10.88A9.2 3 -20 1 0 14.93 8.07"/>'),
    "collapse": ("collapse", '<path d="M9.5 4.5v15M4.5 9.5l5-5 5 5M20 19.5h-5"/>'),
    "expand": ("expand", '<path d="M9.5 4.5v15M4.5 14.5l5 5 5-5M20 4.5h-5"/>'),
    "menu": ("hamburger", '<path d="M4 6.5h16M4 12h16M4 17.5h16"/>'),
    "wallet": ("support", '<rect x="3" y="6.5" width="18" height="13" rx="2.5"/><path d="M3 10.5h18M16 14.5h2.5"/>'),
    # ---- D1.1 window / chrome ----
    "minimize": ("win-min", light('<path d="M5 12h14"/>')),
    "maximize": ("win-max", light('<rect x="5" y="5" width="14" height="14" rx="2"/>')),
    "restore": ("win-restore", light('<rect x="8" y="8" width="11" height="11" rx="1.8"/><path d="M5 15V6.2A1.2 1.2 0 0 1 6.2 5H15"/>')),
    "chevron-down": ("arrow", '<path d="M6 9.5l6 6 6-6"/>'),
    "chevron-up": ("arrow", '<path d="M6 14.5l6-6 6 6"/>'),
    "chevron-left": ("arrow", '<path d="M14.5 6l-6 6 6 6"/>'),
    "chevron-right": ("arrow", '<path d="M9.5 6l6 6-6 6"/>'),
    "arrow-up-right": ("link", '<path d="M7 17 17 7M9 7h8v8"/>'),
    # ---- D1.1 list / arrange ----
    "sort-asc": ("sort", '<path d="M7 5v14M4 8l3-3 3 3"/><path d="M13 8h8M13 12h6M13 16h4"/>'),
    "drag-handle": ("drag", '<path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/>'),
    "layers": ("arrange", '<path d="M12 3 3 8l9 5 9-5z"/><path d="M3 12.5l9 5 9-5M3 17l9 5 9-5"/>'),
    "pin": ("sticky", '<path d="M9 3h6l-1 6 3.2 3.2H6.8L10 9z"/><path d="M12 12.5V21"/>'),
    "search": ("find", '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>'),
    "filter": ("funnel", '<path d="M4 5h16l-6 7v6l-4 2v-8z"/>'),
    "trash": ("delete", '<path d="M4 7h16M9.5 7V4h5v3M6.5 7l1 13h9l1-13M10 11v5M14 11v5"/>'),
    "pencil": ("edit", '<path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19z"/><path d="M14.5 6.5l3 3"/>'),
    "tag": ("label", '<path d="M3.5 11.5 11.5 3.5H20v8.5L12 20z"/><circle cx="16" cy="8" r="1.2" fill="#ffffff"/>'),
    # ---- D1.1 states / security ----
    "lock": ("secure", '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5M12 14.5v2.5"/>'),
    "unlock": ("unsecure", '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 7.5-2M12 14.5v2.5"/>'),
    "bell": ("notify", '<path d="M6 16v-5a6 6 0 0 1 12 0v5l1.5 2.5h-15z"/><path d="M10 21a2 2 0 0 0 4 0"/>'),
    "moon": ("dark", '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>'),
    "warning-triangle": ("alert", '<path d="M12 4 2.8 19.5h18.4z"/><path d="M12 10v4"/><circle cx="12" cy="16.6" r=".9" fill="#ffffff"/>'),
    "check-circle": ("done", '<circle cx="12" cy="12" r="8.5"/><path d="M8.2 12.3l2.6 2.6 5-5.4"/>'),
    "x-circle": ("fail", '<circle cx="12" cy="12" r="8.5"/><path d="M9 9l6 6M15 9l-6 6"/>'),
    "zap-off": ("disabled", '<path d="M13 3 5 13.5h5.5L11 21l8-10.5h-5.5z"/><path d="M3.5 3.5l17 17"/>'),
    "percent": ("value", '<path d="M5.5 18.5 18.5 5.5"/><circle cx="7.5" cy="7.5" r="2.2"/><circle cx="16.5" cy="16.5" r="2.2"/>'),
    "timer": ("clock", '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.8 2M10 2.5h4"/>'),
    # ---- D1.1 network / protocol ----
    "network": ("lan", '<rect x="9.5" y="3" width="5" height="5" rx="1"/><rect x="3" y="16" width="5" height="5" rx="1"/><rect x="16" y="16" width="5" height="5" rx="1"/><path d="M12 8v4M5.5 16v-2h13v2"/>'),
    "protocol-ddp": ("ddp", '<rect x="3" y="9" width="12" height="6" rx="1.5"/><path d="M15 12h6M18 9v3l3-3M8 6h4M8 18h4"/>'),
    "protocol-e131": ("e131", '<path d="M4 12h5l1.5-3.5L12 15l1.5-2.5H20"/><circle cx="20" cy="12" r="1.4" fill="#ffffff"/><circle cx="4" cy="12" r="1.4" fill="#ffffff"/>'),
    "led-strip": ("led", '<path d="M3 15c3.5-6 6.5 6 9 0s5.5 6 9 0"/><circle cx="5" cy="11.5" r=".9" fill="#ffffff"/><circle cx="12" cy="11.5" r=".9" fill="#ffffff"/><circle cx="19" cy="11.5" r=".9" fill="#ffffff"/>'),
    "cloud": ("net", '<path d="M7 18a4.2 4.2 0 0 1-.4-8.4A5.5 5.5 0 0 1 17.3 11 3.8 3.8 0 0 1 17 18z"/>'),
    "database": ("store", '<ellipse cx="12" cy="6" rx="7.5" ry="3"/><path d="M4.5 6v12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"/>'),
    # ---- D1.1 meta ----
    "history": ("recent", '<path d="M4 12a8 8 0 1 0 2.3-5.6"/><path d="M4 3.5V8h4.5"/><path d="M12 8v4.5l3 1.8"/>'),
    "keyboard": ("hotkey", '<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 10.5h.01M10.5 10.5h.01M14 10.5h.01M17 10.5h.01M8 14h8"/>'),
    "book": ("docs", '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 18.5A2.5 2.5 0 0 1 6.5 16H20"/>'),
    "bug": ("debug", '<rect x="8" y="8" width="8" height="10" rx="4"/><path d="M8 12H4M20 12h-4M8.5 8.5 6.5 5.5M15.5 8.5l2-3M9 18l-2 2.5M15 18l2 2.5"/>'),
    "fork": ("git", '<circle cx="7" cy="5.5" r="2"/><circle cx="7" cy="18.5" r="2"/><circle cx="17" cy="8.5" r="2"/><path d="M7 7.5v9M15 8.5c-4 0-5 2.5-5 5"/>'),
    "link": ("connect", '<path d="M9.5 14.5 14.5 9.5"/><path d="M11 6.5l1.8-1.8a3.8 3.8 0 0 1 5.5 5.5L16.5 12M13 17.5l-1.8 1.8a3.8 3.8 0 0 1-5.5-5.5L7.5 12"/>'),
    "unlink": ("disconnect", '<path d="M11 6.5l1.8-1.8a3.8 3.8 0 0 1 5.5 5.5L16.5 12M13 17.5l-1.8 1.8a3.8 3.8 0 0 1-5.5-5.5L7.5 12M4 4l16 16"/>'),
    "cpu-temperature": ("cpu-heat", '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9.5 9.5v5M12 8.5v6M14.5 10.5v4"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>'),
}


def svg(markup: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="24" height="24" {S}>\n  {markup}\n</svg>\n'
    )


# --------------------------------------------------------------------------
# D1.2 empty-state illustrations (multi-tone, NOT colorized by AppIcon;
# muted neutral + accent baked in works in both schemes). 96x64 box.
# --------------------------------------------------------------------------
ILLUS_DIR = ICON_DIR / "illus"
# name -> markup inside <svg viewBox="0 0 96 64">
ILLUS: dict[str, str] = {
    # generic empty list
    "empty": (
        '<rect x="20" y="14" width="56" height="36" rx="6"'
        ' stroke="#777c9e" fill="none" stroke-width="2.2"/>'
        '<path d="M30 26h36M30 32h36M30 38h24" stroke="#414868"'
        ' stroke-width="2.2" stroke-linecap="round"/>'
        '<circle cx="70" cy="46" r="12" fill="none" stroke="#7aa2f7"'
        ' stroke-width="2.6"/><path d="M65 46h10M70 41v10" stroke="#7aa2f7"'
        ' stroke-width="2.6" stroke-linecap="round"/>'
    ),
    # WLED scan found nothing: router + question pulse
    "scan": (
        '<path d="M28 30a22 22 0 0 1 40 0" stroke="#414868"'
        ' stroke-width="2.2" fill="none"/>'
        '<path d="M36 38a13 13 0 0 1 24 0" stroke="#777c9e"'
        ' stroke-width="2.2" fill="none"/>'
        '<circle cx="48" cy="48" r="4.5" fill="#7aa2f7"/>'
        '<path d="M48 48 62 20" stroke="#7aa2f7" stroke-width="2.2"'
        ' stroke-linecap="round"/><circle cx="62" cy="20" r="2.6" fill="#7aa2f7"/>'
    ),
    # no preview signal: screen with slash
    "no-signal": (
        '<rect x="18" y="12" width="60" height="38" rx="5" stroke="#777c9e"'
        ' fill="none" stroke-width="2.2"/><path d="M38 54h20M48 50v4"'
        ' stroke="#777c9e" stroke-width="2.2" stroke-linecap="round"/>'
        '<path d="M30 20l36 22" stroke="#f7768e" stroke-width="2.6"'
        ' stroke-linecap="round"/>'
    ),
    # thermal motif: LED strip over heat waves
    "heat": (
        '<path d="M12 40c8-14 16 14 24 0s16 14 24 0 16 14 24 0"'
        ' stroke="#e0af68" stroke-width="2.6" fill="none"/>'
        '<circle cx="24" cy="26" r="3" fill="#f7768e"/>'
        '<circle cx="48" cy="26" r="3" fill="#e0af68"/>'
        '<circle cx="72" cy="26" r="3" fill="#9ece6a"/>'
    ),
}


def illus_svg(markup: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 64" '
        'width="96" height="64">\n  ' + markup + "\n</svg>\n"
    )

# --------------------------------------------------------------------------
# D1.3 splash/hero composition: LED strip -> light stream. Pure vector,
# scheme-neutral strokes (white + baked accent), scales without loss;
# SplashOverlay.qml animates its glow layer. Written once, not overwritten
# by --check staleness (treated as a hand-tuned asset with a presence guard).
# --------------------------------------------------------------------------
HERO_ART_SVG = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 160" width="420" height="160">
  <defs>
    <linearGradient id="ray" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#7aa2f7" stop-opacity=".9"/>
      <stop offset="1" stop-color="#7aa2f7" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="ray2" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#7dcfff" stop-opacity=".55"/>
      <stop offset="1" stop-color="#7dcfff" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="strip" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#24283b"/>
      <stop offset="1" stop-color="#414868"/>
    </linearGradient>
  </defs>
  <rect x="18" y="128" width="384" height="10" rx="5" fill="url(#strip)" stroke="#777c9e" stroke-width="1" stroke-opacity=".6"/>
  <g>
    <circle cx="42"  cy="133" r="4.6" fill="#7aa2f7"/>
    <circle cx="78"  cy="133" r="4.6" fill="#9db8ff"/>
    <circle cx="114" cy="133" r="4.6" fill="#7dcfff"/>
    <circle cx="150" cy="133" r="4.6" fill="#bb9af7"/>
    <circle cx="186" cy="133" r="4.6" fill="#7aa2f7"/>
    <circle cx="222" cy="133" r="4.6" fill="#9ece6a"/>
    <circle cx="258" cy="133" r="4.6" fill="#e0af68"/>
    <circle cx="294" cy="133" r="4.6" fill="#f7768e"/>
    <circle cx="330" cy="133" r="4.6" fill="#bb9af7"/>
    <circle cx="366" cy="133" r="4.6" fill="#7aa2f7"/>
  </g>
  <g opacity=".9">
    <path d="M42 128 C 60 92, 150 78, 232 52" stroke="url(#ray)"  stroke-width="3" fill="none"/>
    <path d="M114 128 C 140 96, 210 84, 296 64" stroke="url(#ray2)" stroke-width="3" fill="none"/>
    <path d="M186 128 C 200 100, 250 92, 330 76" stroke="url(#ray)" stroke-width="2.4" fill="none"/>
    <path d="M258 128 C 268 106, 300 100, 356 88" stroke="url(#ray2)" stroke-width="2.4" fill="none"/>
    <path d="M330 128 C 336 112, 352 108, 386 98" stroke="url(#ray)" stroke-width="2" fill="none"/>
  </g>
  <g fill="none" stroke="#7aa2f7" stroke-opacity=".5" stroke-width="1.4">
    <circle cx="210" cy="80" r="34" stroke-dasharray="3 7"/>
    <circle cx="210" cy="80" r="54" stroke-dasharray="3 10" stroke-opacity=".28"/>
    <circle cx="210" cy="80" r="74" stroke-dasharray="3 13" stroke-opacity=".14"/>
  </g>
</svg>
'''


def index_js() -> str:
    names = ", ".join(f'"{n}"' for n in sorted(ICONS))
    return "// GENERATED by tools/gen_icons.py - do not edit.\nvar list = [" + names + "]\n"


def main(check: bool = False) -> int:
    stale, missing = [], []
    for name, (_tags, markup) in ICONS.items():
        path = ICON_DIR / f"{name}.svg"
        want = svg(markup)
        if not path.exists():
            missing.append(name)
        elif path.read_text(encoding="utf-8") != want:
            stale.append(name)
    for name, markup in ILLUS.items():
        path = ILLUS_DIR / f"{name}.svg"
        want = illus_svg(markup)
        if not path.exists():
            missing.append(f"illus/{name}")
        elif path.read_text(encoding="utf-8") != want:
            stale.append(f"illus/{name}")
    hero = ICON_DIR.parent / "art" / "hero-art.svg"
    if not hero.exists():
        missing.append("art/hero-art.svg")
    idx = ICON_DIR / "icons_index.js"
    want_idx = index_js()
    if not idx.exists() or idx.read_text(encoding="utf-8") != want_idx:
        stale.append("icons_index.js")
    if check:
        bad = missing + stale
        print(f"icons ok ({len(ICONS)} + {len(ILLUS)} illus)"
              if not bad else f"BAD ICONS: {bad}")
        return 1 if bad else 0
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    ILLUS_DIR.mkdir(parents=True, exist_ok=True)
    (ICON_DIR.parent / "art").mkdir(parents=True, exist_ok=True)
    for name, (_tags, markup) in ICONS.items():
        (ICON_DIR / f"{name}.svg").write_text(svg(markup), encoding="utf-8", newline="\n")
    for name, markup in ILLUS.items():
        (ILLUS_DIR / f"{name}.svg").write_text(illus_svg(markup),
                                               encoding="utf-8", newline="\n")
    if not hero.exists():
        hero.write_text(HERO_ART_SVG, encoding="utf-8", newline="\n")
    idx.write_text(want_idx, encoding="utf-8", newline="\n")
    print(f"wrote {len(ICONS)} icons + {len(ILLUS)} illus + index -> {ICON_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv))
