"""
Live Tkinter localization (driven by core/i18n).

Instead of touching every label call site across the ~20 Tk window modules,
this module walks a realized widget tree and translates the static `text`
options whose English source is known (core/i18n.has_source). The original
English text is remembered on each widget (`_i18n_src`), so switching back
to English restores it exactly.

Coverage:
  * the main window is localized at the end of gui_panels.build_main_gui
    (also covers hot-swap rebuilds, which call build_gui again);
  * every dialog/window built as a tk.Toplevel is auto-localized ~150 ms
    after construction through a patched __init__ (the delay lets the
    opener finish packing its widgets); tkinter.messagebox dialogs are
    Toplevels too and get translated even while modal (Tk modal waits
    still process timers);
  * window titles are translated through the same table;
  * dynamic StringVar labels (FPS, nits) are re-rendered through i18n.t()
    at their update sites (gui/ui_panels) instead of here.
"""

import tkinter as tk

from core import i18n

_installed = False
_listener_added = False
_root = None

# widget option(s) holding display text, checked per class
_TEXT_OPTIONS = ("text",)


def _translate_widget(widget):
    for option in _TEXT_OPTIONS:
        try:
            source = getattr(widget, "_i18n_src", None)
            if source is None:
                try:
                    current = widget.cget(option)
                except tk.TclError:
                    continue
                if not isinstance(current, str) or not i18n.has_source(current):
                    continue
                widget._i18n_src = current
                translated = i18n.t(current)
                if translated != current:
                    widget.configure(**{option: translated})
            else:
                translated = i18n.t(source)
                if widget.cget(option) != translated:
                    widget.configure(**{option: translated})
        except (tk.TclError, AttributeError):
            continue


def _translate_title(top):
    try:
        source = getattr(top, "_i18n_title_src", None)
        if source is None:
            current = top.title()
            if not current or not i18n.has_source(current):
                return
            top._i18n_title_src = current
            translated = i18n.t(current)
            if translated != current:
                top.title(translated)
        else:
            translated = i18n.t(source)
            if top.title() != translated:
                top.title(translated)
    except (tk.TclError, AttributeError):
        pass


def localize(top):
    """Translate `top`'s title and every static text widget below it."""
    try:
        if not top.winfo_exists():
            return
    except tk.TclError:
        return
    _translate_title(top)
    stack = [top]
    while stack:
        widget = stack.pop()
        try:
            children = widget.winfo_children()
        except tk.TclError:
            continue
        if isinstance(widget, (tk.Toplevel, tk.Tk)):
            _translate_title(widget)
        try:
            # widgets driven by a textvariable are dynamic — left to t()
            # at their update sites, never touched here
            if widget.winfo_class() not in ("Toplevel", "Tk"):
                _translate_widget(widget)
        except tk.TclError:
            pass
        stack.extend(children)


def rescan():
    """Re-translate the whole live Tk tree (main window + every Toplevel)."""
    if _root is None:
        return
    try:
        localize(_root)
        for child in _root.winfo_children():
            if isinstance(child, tk.Toplevel):
                localize(child)
    except tk.TclError:
        pass


def install(root):
    """Patch tk.Toplevel for auto-localization and register the language
    listener. Idempotent; call once per Tk root (hot-swap rebuilds)."""
    global _installed, _listener_added, _root
    _root = root

    if not _installed:
        original_init = tk.Toplevel.__init__

        def _patched_init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            try:
                # dialogs finish building synchronously inside the opener;
                # by the time the event loop breathes, the tree is complete
                self.after(150, lambda w=self: localize(w))
            except tk.TclError:
                pass

        tk.Toplevel.__init__ = _patched_init
        _installed = True

    if not _listener_added:
        i18n.add_listener(lambda _lang: _root_rescan_safely())
        _listener_added = True


def _root_rescan_safely():
    try:
        if _root is not None and _root.winfo_exists():
            _root.after(0, rescan)
    except tk.TclError:
        pass
