"""Hot-swap stress runner (roadmap F6.6, acceptance 7.7).

Runs the REAL hot-swap engine in a headless process and switches
Tkinter <-> PySide6 N times back to back. The pass/fail signal is the
process exit code plus the printed markers (an access violation gives a
non-zero rc with no traceback — roadmap V13, so this must run in a
subprocess, never in-process).

Markers (parsed by tests/test_swap_stability.py):
    SWAPS=<n>              completed toolkit handoffs (expect 2*CYCLES)
    PIPELINE base/end      ddp/capture/preview counter snapshots
    RSS=<kb> KB drift      working-set growth over the whole run
    STRESS-DONE            reached the clean end of the loop (exit 0)

Options (env): SWAP_CYCLES (default 8), SWAP_SETTLE_S (0.5),
SPECTR_SWAP_MIN_MS (0 — no overlay floor in stress), SPECTR_QUIET=1.
"""

import os
import sys
import threading
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("SPECTR_SWAP_MIN_MS", "0")
os.environ.setdefault("SPECTR_QUIET", "1")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "script")
sys.path.insert(0, SCRIPT)

CYCLES = int(os.environ.get("SWAP_CYCLES", "8"))
SETTLE_S = float(os.environ.get("SWAP_SETTLE_S", "0.5"))
SWAP_TIMEOUT_S = 20.0


def rss_kb() -> int:
    try:
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD),
                        ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t)]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc),
                                                 pmc.cb)
        return int(pmc.WorkingSetSize // 1024)
    except Exception:
        return 0


def pipeline_rates(app) -> tuple:
    """Per-second fps figures maintained by the capture loop itself
    (independent of which toolkit is on screen)."""
    def i(name):
        return int(getattr(app, name, 0) or 0)
    return (i("capture_fps_real"), i("ddp_fps_real"), i("preview_fps_real"))


def main() -> int:
    import tkinter as tk

    import bootstrap
    from facade.hotswap import request_exit, request_switch, run_framework_loop
    from facade.ui_facade import attach_phase0_layer
    from main import GPUCaptureApp

    root = tk.Tk()
    root.withdraw()
    app = GPUCaptureApp.__new__(GPUCaptureApp)
    bootstrap.build(app, root, build_gui=False)
    root.withdraw()                      # carrier stays hidden (V26)
    app.preview_host = "tk"
    facade, _tkb = attach_phase0_layer(app)

    done = threading.Event()
    failures = []

    def driver():
        try:
            time.sleep(2.0)              # first toolkit up, threads warm
            app.start_threads()          # idempotent; ensure pipeline live
            time.sleep(1.0)
            base = pipeline_rates(app)
            sw0 = int(getattr(app, "_swap_complete", 0))
            timings = []
            for cycle in range(CYCLES):
                fw = getattr(app, "ui_backend_framework", "tkinter")
                other = "pyside6" if fw == "tkinter" else "tkinter"
                t0 = time.perf_counter()
                if not request_switch(app, other):
                    raise AssertionError(
                        f"cycle {cycle}: request_switch({other}) refused")
                deadline = time.time() + SWAP_TIMEOUT_S
                while (getattr(app, "ui_backend_framework", fw) == fw
                       and time.time() < deadline):
                    time.sleep(0.02)
                handoff_ms = (time.perf_counter() - t0) * 1000.0
                timings.append(handoff_ms)
                if getattr(app, "ui_backend_framework", fw) == fw:
                    raise AssertionError(
                        f"cycle {cycle}: swap to {other} timed out "
                        f"(stuck on {fw})")
                time.sleep(SETTLE_S)
            sw = int(getattr(app, "_swap_complete", 0)) - sw0
            if sw < CYCLES:
                raise AssertionError(f"only {sw} handoffs, expected "
                                     f"{CYCLES}")
            # pipeline health AFTER all swaps: capture fps counters are fed
            # by the capture-loop thread itself (toolkit-independent) —
            # zero means the worker stopped, which a swap must never do.
            time.sleep(1.5)
            end = pipeline_rates(app)
            live = "yes" if end[0] > 0 else "no-if-idle"
            # state mirror still 1:1 after every toolkit generation
            app.state.set("stress.probe", sw)
            if app.state.get("stress.probe") != sw:
                raise AssertionError("state mirror broken after swaps")
            rss = rss_kb()
            print(f"SWAPS={sw}")
            print(f"PIPELINE base={base} end={end} live={live}")
            print(f"HANDOFF_MS med={sorted(timings)[len(timings)//2]:.0f} "
                  f"max={max(timings):.0f}")
            print(f"RSS={rss} KB")
        except Exception as e:  # driver problems must fail the process
            failures.append(repr(e))
        finally:
            try:
                request_exit(app)
            except Exception:
                pass
            done.set()

    t = threading.Thread(target=driver, daemon=True)
    t.start()
    rss0 = rss_kb()
    rc_loop = run_framework_loop(app, facade, "tkinter", quiet=True)
    t.join(timeout=30.0)

    for f in failures:
        print(f"DRIVER-FAIL {f}")
    if failures:
        return 1
    print(f"RSS0={rss0} KB drift={rss_kb() - rss0} KB rc_loop={rc_loop}")
    print("STRESS-DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
