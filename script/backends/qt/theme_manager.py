"""Runtime theme presets + accent studio (roadmap D7).

The generated Theme.qml singleton owns static tokens; this module computes a
small override *map* that Theme.qml re-reads through the
`bridge.themeOverrides` context property (singleton -> context object works,
probe-verified in W5). Keys are camelCase token names; values are
"#rrggbb"/"#aarrggbb" strings, scheme-split maps included:

    {"accent": {"dark": "...", "light": "..."},
     "meshDark": [...], "meshLight": [...]}

Only the keys present in the map are overridden - midnight returns {} and the
generated defaults apply verbatim.
"""
from __future__ import annotations


def _hsl_to_hex(h: float, s: float, l: float) -> str:
    """Standard HSL -> #rrggbb. h in degrees, s/l in 0..1."""
    h = (h % 360.0) / 60.0
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs(h % 2 - 1))
    m = l - c / 2
    if h < 1:
        r, g, b = c, x, 0
    elif h < 2:
        r, g, b = x, c, 0
    elif h < 3:
        r, g, b = 0, c, x
    elif h < 4:
        r, g, b = 0, x, c
    elif h < 5:
        r, g, b = x, 0, c
    else:
        r, g, b = c, 0, x
    to = lambda v: round((v + m) * 255)  # noqa: E731
    return "#{:02x}{:02x}{:02x}".format(to(r), to(g), to(b))


def _pair(dark: str, light: str) -> dict:
    return {"dark": dark, "light": light}


def accent_studio(hue: float) -> dict:
    """D7.3: hue slider -> accent / accentHover / secondary / track.

    The studio derives a *harmonious* pair instead of rotating every scheme
    colour (dark keeps the base lightness, light scheme a deeper cut):
    """
    hue = float(hue) % 360.0
    a_dark = _hsl_to_hex(hue, 0.85, 0.72)
    a_hover = _hsl_to_hex(hue, 0.92, 0.80)
    a_light = _hsl_to_hex(hue, 0.62, 0.57)
    a_hover_l = _hsl_to_hex(hue, 0.68, 0.66)
    # secondary: split complementary (+30deg, same family), used by gradTrack
    s_dark = _hsl_to_hex((hue + 30) % 360.0, 0.80, 0.74)
    s_light = _hsl_to_hex((hue + 30) % 360.0, 0.55, 0.55)
    return {
        "accent": _pair(a_dark, a_light),
        "accentHover": _pair(a_hover, a_hover_l),
        "secondary": _pair(s_dark, s_light),
        "focusColor": _pair(a_dark, a_light),
    }


# ---------------------------------------------------------------------------
# D7.2 curated presets. Keys MUST stay in sync with Theme.qml override names.
# Each preset = full replacement: colors, gradient stops, mesh palettes.
# ---------------------------------------------------------------------------

PRESETS: dict[str, dict] = {
    "midnight": {},          # the generated Tokyo-Night base - no overrides
    "aurora": {
        "bg": _pair("#0e1420", "#eef4fa"),
        "bgElevated": _pair("#141d2e", "#ffffff"),
        "bgHover": _pair("#1d2b42", "#dde8f6"),
        "border": _pair("#2c405f", "#c2d4ea"),
        "textMain": _pair("#c3d6f2", "#22304a"),
        "textDim": _pair("#6f87a6", "#5f7694"),
        "accent": _pair("#22d3ee", "#0e7490"),
        "accentHover": _pair("#6ee7f5", "#155e75"),
        "secondary": _pair("#a78bfa", "#6d28d9"),
        "violet": _pair("#a78bfa", "#6d28d9"),
        "success": _pair("#34d399", "#047857"),
        "warning": _pair("#fbbf24", "#b45309"),
        "error": _pair("#fb7185", "#be123c"),
        "heroTop": _pair("#ff123452", "#ffcaeefa"),
        "heroMid": _pair("#ff101a2e", "#fff0f7fd"),
        "railStart": _pair("#ff16233a", "#ffffffff"),
        "railEnd": _pair("#ff0f1830", "#fff0f5fb"),
        "scrimA": _pair("#66030a18", "#55b9d8f0"),
        "scrimB": _pair("#cc030a18", "#99b9d8f0"),
        "meshDark": ["#134e5e", "#1e3a8a", "#4c1d95"],
        "meshLight": ["#c9ecf7", "#d3e4fb", "#e8dcf8"],
        "sectionAccent.sdr": _pair("#22d3ee", "#0e7490"),
        "sectionAccent.hdr": _pair("#a78bfa", "#6d28d9"),
        "sectionAccent.gamma": _pair("#34d399", "#047857"),
        "sectionAccent.hdrpq": _pair("#38bdf8", "#0369a1"),
        "sectionAccent.calibration": _pair("#fbbf24", "#b45309"),
        "sectionAccent.mapping": _pair("#22d3ee", "#0e7490"),
        "sectionAccent.wled": _pair("#4ade80", "#15803d"),
        "sectionAccent.power": _pair("#fbbf24", "#b45309"),
        "sectionAccent.info": _pair("#a78bfa", "#6d28d9"),
        "sectionAccent.settings": _pair("#6f87a6", "#5f7694"),
    },
    "graphite": {
        "bg": _pair("#121316", "#f5f5f7"),
        "bgElevated": _pair("#1c1d22", "#ffffff"),
        "bgHover": _pair("#26272e", "#e8e8ee"),
        "border": _pair("#3a3c46", "#ced0d9"),
        "textMain": _pair("#d7d9e0", "#26262b"),
        "textDim": _pair("#8b8f9c", "#6c6f7a"),
        "accent": _pair("#c8cdd8", "#3b3f49"),
        "accentHover": _pair("#e2e5ec", "#555a66"),
        "secondary": _pair("#9aa0ad", "#5f6470"),
        "violet": _pair("#9aa0ad", "#5f6470"),
        "success": _pair("#7ecf8f", "#2f7d43"),
        "warning": _pair("#d8b671", "#8a6d1f"),
        "error": _pair("#e07a86", "#b03a48"),
        "heroTop": _pair("#ff23252b", "#ffdfe0e6"),
        "heroMid": _pair("#ff1b1c21", "#fff2f3f6"),
        "railStart": _pair("#ff22242a", "#ffffffff"),
        "railEnd": _pair("#ff1a1b20", "#fff3f3f6"),
        "scrimA": _pair("#60000000", "#55c9ccd6"),
        "scrimB": _pair("#c0000000", "#99c9ccd6"),
        "meshDark": ["#2b2e36", "#1f2126", "#292c34"],
        "meshLight": ["#dcdde4", "#d5d6dd", "#e2e3e9"],
        "sectionAccent.sdr": _pair("#c8cdd8", "#3b3f49"),
        "sectionAccent.hdr": _pair("#9aa0ad", "#5f6470"),
        "sectionAccent.gamma": _pair("#7ecf8f", "#2f7d43"),
        "sectionAccent.hdrpq": _pair("#a8adb8", "#4a4e58"),
        "sectionAccent.calibration": _pair("#d8b671", "#8a6d1f"),
        "sectionAccent.mapping": _pair("#c8cdd8", "#3b3f49"),
        "sectionAccent.wled": _pair("#a8dadc", "#3a7ca5"),
        "sectionAccent.power": _pair("#d8b671", "#8a6d1f"),
        "sectionAccent.info": _pair("#c8cdd8", "#3b3f49"),
        "sectionAccent.settings": _pair("#8b8f9c", "#6c6f7a"),
    },
    "ember": {
        "bg": _pair("#1b130e", "#fbf4ec"),
        "bgElevated": _pair("#251a13", "#fffdf9"),
        "bgHover": _pair("#30231a", "#f4e8da"),
        "border": _pair("#4a3527", "#ddc8ad"),
        "textMain": _pair("#f0dcc8", "#3a2c20"),
        "textDim": _pair("#9c8069", "#8a7260"),
        "accent": _pair("#f59e0b", "#b45309"),
        "accentHover": _pair("#fbbf24", "#92400e"),
        "secondary": _pair("#fb7185", "#be123c"),
        "violet": _pair("#c084fc", "#7e22ce"),
        "success": _pair("#84cc16", "#4d7c0f"),
        "warning": _pair("#fbbf24", "#b45309"),
        "error": _pair("#f87171", "#b91c1c"),
        "heroTop": _pair("#ff3d2412", "#ffeeddca"),
        "heroMid": _pair("#ff291a10", "#fff9f1e7"),
        "railStart": _pair("#ff2e1e13", "#ffffffff"),
        "railEnd": _pair("#ff241709", "#fff7f0e4"),
        "scrimA": _pair("#661c0c04", "#55e8d5bb"),
        "scrimB": _pair("#cc1c0c04", "#99e8d5bb"),
        "meshDark": ["#5b2c0e", "#43140b", "#3a1d0a"],
        "meshLight": ["#f5e3c8", "#f2d8c0", "#eee0f0"],
        "sectionAccent.sdr": _pair("#f59e0b", "#b45309"),
        "sectionAccent.hdr": _pair("#c084fc", "#7e22ce"),
        "sectionAccent.gamma": _pair("#84cc16", "#4d7c0f"),
        "sectionAccent.hdrpq": _pair("#fb923c", "#c2410c"),
        "sectionAccent.calibration": _pair("#fbbf24", "#b45309"),
        "sectionAccent.mapping": _pair("#f59e0b", "#b45309"),
        "sectionAccent.wled": _pair("#fb7185", "#be123c"),
        "sectionAccent.power": _pair("#fbbf24", "#b45309"),
        "sectionAccent.info": _pair("#c084fc", "#7e22ce"),
        "sectionAccent.settings": _pair("#9c8069", "#8a7260"),
    },
}

PRESET_IDS = list(PRESETS.keys())


def overrides_for(preset: str, accent_hue: float | None = None) -> dict:
    """Preset map, optionally composed with the D7.3 accent-studio hue.

    Composition order: preset base, then hue wins on the keys it touches
    (live studio over a chosen base).
    """
    import copy
    base = copy.deepcopy(PRESETS.get(preset, {}))
    if accent_hue is not None:
        base.update(accent_studio(accent_hue))
    return base


# midnight base fallbacks (match the generated theme.json dark defaults)
_BASE_FB = ["#7aa2f7", "#7dcfff", "#9ece6a"]


def swatches(preset: str) -> list:
    """Three dark-scheme colors (accent/secondary/success) for the Settings
    preset mini-preview; unknown presets fall back to the midnight base."""
    m = PRESETS.get(preset, {})
    out = []
    for key, fb in zip(("accent", "secondary", "success"), _BASE_FB):
        v = m.get(key)
        out.append(v["dark"] if v is not None else fb)
    return out


