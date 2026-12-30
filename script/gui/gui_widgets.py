"""Reusable Tk widget factories (refactoring wave 1).

Extracted from GPUCaptureApp:
  create_checkbox / create_radiobutton /
  create_checkbox_with_var / create_color_control_row.

All functions take the app color dict explicitly instead of self.colors,
so they can be used both from the main window and child panels.
"""

import tkinter as tk
from tkinter import ttk


def create_checkbox(parent, text, variable, colors):
    """Create custom checkbox with modern design"""
    frame = tk.Frame(parent, bg=parent.cget("bg"))
    frame.pack(side="left", padx=4)

    cb = tk.Checkbutton(
        frame,
        text=text,
        variable=variable,
        font=("Segoe UI", 9),
        bg=parent.cget("bg"),
        fg=colors["text_main"],
        selectcolor=colors["panel_bg"],
        activebackground=parent.cget("bg"),
        activeforeground=colors["text_main"],
        indicatoron=False,
        bd=1,
        relief="flat",
        highlightthickness=0,
        padx=6,
        pady=4
    )
    cb.pack()

    def on_click():
        if variable.get():
            cb.config(bg=colors["panel_bg"], fg=colors["accent"])
        else:
            cb.config(bg=parent.cget("bg"), fg=colors["text_main"])

    variable.trace_add("write", lambda *args: on_click())
    on_click()
    return cb


def create_radiobutton(parent, text, variable, value, colors, command=None):
    """Create custom radio button"""
    rb = tk.Radiobutton(
        parent,
        text=text,
        variable=variable,
        value=value,
        font=("Segoe UI", 9),
        bg=parent.cget("bg"),
        fg=colors["text_main"],
        selectcolor=colors["panel_bg"],
        activebackground=parent.cget("bg"),
        activeforeground=colors["accent"],
        indicatoron=False,
        bd=1,
        relief="flat",
        highlightthickness=0,
        padx=8,
        pady=4,
        command=command
    )
    rb.pack(side="left", padx=(4, 12))

    def on_change(*args):
        if variable.get() == value:
            rb.config(bg=colors["panel_bg"], fg=colors["accent"])
        else:
            rb.config(bg=parent.cget("bg"), fg=colors["text_main"])

    variable.trace_add("write", lambda *args: on_change())
    on_change()
    return rb


def create_checkbox_with_var(parent, text, variable):
    """Create checkbox with auto-update"""
    cb = ttk.Checkbutton(parent, text=text, variable=variable)
    cb.pack(anchor="w", padx=5, pady=2)
    return cb


def create_color_control_row(parent, label_text, var, min_val, max_val,
                             colors, resolution=1.0, on_change=None):
    """Create color control row"""
    row = tk.Frame(parent, bg=colors["bg"])
    row.pack(fill="x", padx=5)

    label = tk.Label(row, text=label_text, bg=colors["bg"], fg=colors["text_dim"], width=12, anchor="w")
    label.pack(side="left")

    val_label = tk.Label(row, textvariable=var, bg=colors["bg"], fg=colors["accent"], font=("Consolas", 9))
    val_label.pack(side="left", padx=(8, 4))

    scale = tk.Scale(
        row,
        from_=min_val, to=max_val,
        resolution=resolution,
        orient="horizontal",
        variable=var,
        showvalue=False,
        bg=colors["bg"],
        fg=colors["text_main"],
        troughcolor=colors["border"],
        highlightthickness=0,
        width=8
    )
    scale.pack(side="left", fill="x", expand=True, padx=(4, 0))

    if on_change:
        var.trace_add("write", lambda *a: on_change())

    return row
