"""Composition root for GPUCaptureApp (refactoring wave 4, step 1).

``build(app, root)`` populates the app object in the exact order the original
``GPUCaptureApp.__init__`` did, then builds the GUI.  The per-step bodies live in
``app_state.py``; the delegates on the class (``_setup_window_geometry``, ...
``_init_custom_gamma``, ``_init_wave3``) pass the bootstrap globals (WLED_DEVICES,
queue sizes, availability flags, ...) so ``main.py`` stays the single source of
truth for them.

Ordering contract (do NOT reorder without care -- several steps depend on the
state produced by earlier ones, e.g. init_wave3 reads app.pq_values produced by
init_input_vars):

    _setup_window_geometry
    _init_core_state
    _init_stream1_vars
    _init_managers
    _init_power_and_thermal_state
    _init_stream2_state
    _init_protocol_lut
    _init_input_vars
    _init_custom_gamma
    _init_wave3
    build_gui            # threads are started later, after mainloop is ready
"""


def build(app, root, build_gui=True):
    """Populate ``app`` and build its GUI.  See module docstring for ordering.

    ``build_gui=False`` is used by the Qt shell (roadmap F2.1): the Tk panel
    tree is skipped, state/traces still initialize, QtBackend paints instead.
    """
    app.root = root
    app.root.title("Spectr aLED")

    app._setup_window_geometry()
    app._init_core_state()
    app._init_stream1_vars()
    app._init_managers()
    app._init_power_and_thermal_state()
    app._init_stream2_state()
    app._init_protocol_lut()
    app._init_input_vars()
    app._init_custom_gamma()
    app._init_wave3()

    # Build the GUI last (threads are started later, after mainloop is ready).
    if build_gui:
        app.build_gui()
