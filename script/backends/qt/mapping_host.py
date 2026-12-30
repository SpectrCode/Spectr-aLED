"""MappingModel(QObject) — QML proxy over the framework-agnostic mapping core
(roadmap F5.2). No C++ needed: a QObject of slots/properties reusing the
single `bridge` context property; QtBridge re-emits mappingChanged so QML
keeps ONE notification surface.

The heavy data logic lives in mapping/model.py (Tk-parity pure code); this
layer adds Qt signals, the 2048-shade rainbow palette (exact
maping.get_rainbow_color values as #rrggbb strings, indexed (n-1) % 2048 —
the gradient is cyclic), toasts and file IO.

Autosave target is the same file the Tk window uses (script/mapping_data.json),
so both frontends restore the identical session (byte-compare acceptance).
"""

from __future__ import annotations

import os

from mapping.model import MappingCore, get_rainbow_color
from PySide6.QtCore import QObject, Signal, Slot


def default_autosave_path() -> str:
    from path_utils import get_script_dir
    return os.path.join(get_script_dir(), "mapping_data.json")


class MappingModel(QObject):
    mappingChanged = Signal()

    def __init__(self, toast=None, path_provider=default_autosave_path,
                 parent=None) -> None:
        super().__init__(parent)
        self.core = MappingCore(path_provider)
        self._toast = toast or (lambda text, tone: None)
        self._palette: list[str] | None = None
        self._loaded_once = False

    # ------------------------------------------------------------- palette
    @Slot(result="QVariantList")
    def palette(self) -> list:
        if self._palette is None:
            self._palette = [f"#{r:02x}{g:02x}{b:02x}"
                             for r, g, b in (get_rainbow_color(i)
                                             for i in range(2048))]
        return self._palette

    # ------------------------------------------------------------ snapshot
    @Slot(result="QVariantMap")
    def snapshot(self) -> dict:
        core = self.core
        layout = core.layout()
        cells = [{"r": r, "c": c, "n": n}
                 for (r, c), n in layout["numbers"].items()]
        return {
            "rows": core.rows, "cols": core.cols, "cellSize": core.cell_size,
            "pending": bool(core.expecting_second_point),
            "tempStart": list(core.temp_segment_start)
                         if core.temp_segment_start else None,
            "segments": [[s[0][0], s[0][1], s[1][0], s[1][1]]
                         for s in core.segments],
            "cells": cells,
            "ledCount": layout["count"],
            "canUndo": bool(core.history),
            "saveTick": core.save_tick,
        }

    @Slot(int, int, int, int, result=bool)
    def collision(self, r1: int, c1: int, r2: int, c2: int) -> bool:
        return self.core.collision((int(r1), int(c1)), (int(r2), int(c2)))

    # --------------------------------------------------------------- edits
    def _changed(self, tag: str = "") -> str:
        self.mappingChanged.emit()
        return tag

    @Slot(int, int, result=str)
    def leftClick(self, r: int, c: int) -> str:
        return self._changed(self.core.left_click(int(r), int(c)))

    @Slot(int, int, result=str)
    def rightClick(self, r: int, c: int) -> str:
        return self._changed(self.core.right_click(int(r), int(c)))

    @Slot(result=bool)
    def undo(self) -> bool:
        ok = self.core.undo()
        if ok:
            self._changed()
        return ok

    @Slot()
    def reset(self) -> None:
        self.core.reset()
        self._changed()
        self._toast("Mapping reset (autosave file deleted)", "neutral")

    @Slot(int, int, result=bool)
    def setSize(self, rows: int, cols: int) -> bool:
        ok = self.core.set_size(rows, cols)
        if ok:
            self._changed()
        return ok

    @Slot(int, result=bool)
    def setCellSize(self, px: int) -> bool:
        ok = self.core.set_cell_size(px)
        if ok:
            self._changed()
        return ok

    # ----------------------------------------------------------------- IO
    @Slot(str, result=bool)
    def saveTo(self, path: str) -> bool:
        if not path:
            return False
        if not self.core.segments:
            self._toast("No defined segments!", "warning")
            return False
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.core.export())
            self._toast("Mapping saved!", "success")
            return True
        except OSError as e:
            self._toast(f"Failed to save: {e}", "error")
            return False

    @Slot(str, result=bool)
    def loadFrom(self, path: str) -> bool:
        if not path:
            return False
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            count = self.core.import_text(text)
            self._toast(f"Mapping loaded ({count} points, "
                        f"{self.core.rows}x{self.core.cols} grid)", "success")
            self._changed()
            return True
        except OSError as e:
            self._toast(f"Failed to load: {e}", "error")
            return False

    @Slot(result=bool)
    def autoLoad(self) -> bool:
        """First page visit restores the shared autosave session (Tk parity:
        LEDMapper opens with load_auto_save). Idempotent afterwards."""
        if self._loaded_once:
            return False
        self._loaded_once = True
        found = self.core.load_auto()
        self._changed()
        return found
