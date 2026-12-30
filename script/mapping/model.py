"""Framework-agnostic LED mapping core (roadmap F5.1 risk item).

Pure data logic copied 1:1 from mapping/maping.py LEDMapper so the Qt page
and the Tk window share identical semantics (byte-compare autosave is an
acceptance criterion). No tkinter / Qt imports here.

State: rows, cols, cell_size, segments [((r1,c1),(r2,c2)), ...],
expecting_second_point, temp_segment_start, undo history, occupied cells.
Autosave schema matches LEDMapper.save_auto_save exactly:
{"rows", "cols", "cell_size", "segments:[{start:[r,c],end:[r,c]}]",
 "expecting_second_point", "temp_segment_start"} written with
json.dump(indent=2, ensure_ascii=False).
"""

from __future__ import annotations

import colorsys
import json
import os
from collections.abc import Callable


def get_rainbow_color(index: int, total_colors: int = 2048) -> tuple:
    """Tk parity: cyclic full-RGB gradient (maping.py LEDMapper)."""
    hue = (index * 360) // total_colors
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 1.0, 1.0)
    return int(r * 255), int(g * 255), int(b * 255)


def segment_cells(start, end) -> list:
    """All cells from A to B inclusive (horizontal/vertical only)."""
    r1, c1 = start
    r2, c2 = end
    cells: list = []
    if r1 == r2:
        rng = range(c1, c2 + 1) if c1 <= c2 else range(c1, c2 - 1, -1)
        cells = [(r1, c) for c in rng]
    elif c1 == c2:
        rng = range(r1, r2 + 1) if r1 <= r2 else range(r1, r2 - 1, -1)
        cells = [(r, c1) for r in rng]
    return cells


def compute_layout(segments) -> dict:
    """Global numbering identical to LedPath.compute / LEDMapper.redraw_path:
    a cell inherits the FIRST segment that covers it (later overlaps are
    not numbered). Returns {"numbers": {(r,c): n}, "count": n}."""
    numbers: dict = {}
    global_num = 0
    for start, end in segments:
        for cell in segment_cells(start, end):
            if cell in numbers:
                continue
            global_num += 1
            numbers[cell] = global_num
    return {"numbers": numbers, "count": global_num}


def occupied_cells(segments) -> set:
    cells: set = set()
    for start, end in segments:
        cells.update(segment_cells(start, end))
    return cells


def collides(segments, start, end) -> bool:
    """True when the candidate segment touches an already occupied cell."""
    return bool(set(segment_cells(start, end)) & occupied_cells(segments))


def export_text(segments) -> str:
    """Tk save format (maping.py save_async parity): '<n>: <r>,<c>' per cell
    enumerated per segment WITHOUT coverage skipping (overlapped cells are
    written again under a new number) — byte-identical to the Tk window."""
    n = 0
    out = []
    for start, end in segments:
        for cell in segment_cells(start, end):
            n += 1
            out.append(f"{n}: {cell[0]},{cell[1]}\n")
    return "".join(out)


def parse_text(text: str) -> list:
    """Tk load format: every parsed point becomes a standalone segment
    ((r,c),(r,c)), sorted by number (maping.py load parity)."""
    points_by_number: dict = {}
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(":")
        if len(parts) != 2:
            continue
        try:
            num = int(parts[0].strip())
            coords = parts[1].strip().split(",")
            if len(coords) == 2:
                points_by_number[num] = (int(coords[0].strip()),
                                         int(coords[1].strip()))
        except ValueError:
            continue
    return [((x, y), (x, y)) for x, y in
            (points_by_number[n] for n in sorted(points_by_number))]


class MappingCore:
    """Undoable session model with autosave, Tk-parity semantics."""

    def __init__(self, path: Callable[[], str]) -> None:
        self._path = path
        self.rows = 10
        self.cols = 10
        self.cell_size = 25
        self.segments: list = []
        self.history: list = []
        self.expecting_second_point = False
        self.temp_segment_start = None
        self.save_tick = 0  # bumps on every autosave write (UI indicator)

    # ------------------------------------------------------------ geometry
    def valid_cell(self, r: int, c: int) -> bool:
        return 0 <= r < self.rows and 0 <= c < self.cols

    def layout(self) -> dict:
        return compute_layout(self.segments)

    def collision(self, start, end) -> bool:
        return collides(self.segments, start, end)

    # ------------------------------------------------------------ editing
    def _push_history(self) -> None:
        self.history.append({
            "segments": [(s[0], s[1]) for s in self.segments],
            "expecting_second_point": self.expecting_second_point,
            "temp_start": self.temp_segment_start,
        })

    def left_click(self, r: int, c: int) -> str:
        """Line mode (Tk handle_left_click parity). Returns an event tag
        for UI feedback/toasts."""
        if not self.valid_cell(r, c):
            return "ignored"
        if not self.expecting_second_point:
            self.temp_segment_start = (r, c)
            self.expecting_second_point = True
            self.autosave()
            return "anchor"
        start = self.temp_segment_start
        if start != (r, c):
            r1, c1 = start
            r2, c2 = r, c
            if r1 == r2 or c1 == c2:
                self._push_history()
                self.segments.append(((r1, c1), (r2, c2)))
        self.expecting_second_point = False
        self.temp_segment_start = None
        self.autosave()
        return "segment"

    def right_click(self, r: int, c: int) -> str:
        """Single point segment (Tk handle_right_click parity)."""
        if not self.valid_cell(r, c):
            return "ignored"
        self._push_history()
        self.segments.append(((r, c), (r, c)))
        self.autosave()
        return "point"

    def undo(self) -> bool:
        """LedMapper.undo parity: restore segments, clear pending anchor."""
        if not self.history:
            return False
        prev = self.history.pop()
        self.segments = list(prev["segments"])
        self.expecting_second_point = False
        self.temp_segment_start = None
        self.autosave()
        return True

    def reset(self) -> None:
        """LedMapper.reset parity: wipe all state + delete autosave file
        (the file is NOT rewritten — Tk recreates it on the next edit)."""
        self.segments = []
        self.history = []
        self.expecting_second_point = False
        self.temp_segment_start = None
        try:
            path = self._path()
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    # ------------------------------------------------------------ settings
    def set_size(self, rows: int | None = None,
                 cols: int | None = None) -> bool:
        """Tk on_size_change parity: ignore empty/<=0/non-numeric, drop the
        pending anchor, keep segments."""
        try:
            new_rows = self.rows if rows is None else int(rows)
            new_cols = self.cols if cols is None else int(cols)
        except (TypeError, ValueError):
            return False
        if new_rows <= 0 or new_cols <= 0:
            return False
        self.rows, self.cols = new_rows, new_cols
        self.expecting_second_point = False
        self.temp_segment_start = None
        return True

    def set_cell_size(self, value) -> bool:
        try:
            v = int(value)
        except (TypeError, ValueError):
            return False
        if v <= 0:
            return False
        self.cell_size = v
        return True

    # ------------------------------------------------------------ autosave
    def autosave(self) -> None:
        """LedMapper.save_auto_save byte-parity."""
        try:
            segments_data = [{"start": list(s), "end": list(e)}
                             for s, e in self.segments]
            data = {
                "rows": int(self.rows),
                "cols": int(self.cols),
                "cell_size": self.cell_size,
                "segments": segments_data,
                "expecting_second_point": self.expecting_second_point,
                "temp_segment_start": None,
            }
            if self.temp_segment_start is not None:
                data["temp_segment_start"] = list(self.temp_segment_start)
            with open(self._path(), "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self.save_tick += 1
        except OSError:
            pass

    def load_auto(self) -> bool:
        """LedMapper.load_auto_save parity. Returns True when a file existed."""
        path = self._path()
        if not os.path.exists(path):
            return False
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.rows = int(data.get("rows", 10))
            self.cols = int(data.get("cols", 10))
            self.cell_size = int(data.get("cell_size", 25))
            self.segments = [(tuple(seg["start"]), tuple(seg["end"]))
                             for seg in data.get("segments", [])]
            self.expecting_second_point = bool(
                data.get("expecting_second_point", False))
            temp = data.get("temp_segment_start")
            self.temp_segment_start = tuple(temp) if temp else None
            return True
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"[WARN] Failed to load auto-save: {e}")
            return False

    # ------------------------------------------------------------ file IO
    def export(self) -> str:
        return export_text(self.segments)

    def import_text(self, text: str) -> int:
        """Tk load parity (each kept point becomes its own segment) plus
        auto-fit: the grid resizes to the bounding box of the loaded file
        (rows = max row + 1, cols = max col + 1) so every point fits;
        negative coordinates are unpicklable and skipped."""
        kept = [(s, e) for (s, e) in parse_text(text)
                if s[0] >= 0 and s[1] >= 0]
        if kept:
            self.rows = max(s[0] for s, _e in kept) + 1
            self.cols = max(s[1] for s, _e in kept) + 1
        self.segments = kept
        self.expecting_second_point = False
        self.temp_segment_start = None
        self.autosave()
        return len(self.segments)
