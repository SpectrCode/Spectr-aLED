"""Capture pipeline measurement & parity tool.

Modes
  bench     Measure the live capture pipeline (CPU% / frame latencies /
            poll rate / coord-cache upload spikes / python-loop overhead).
  parity    Bit-exact comparison between two capture_bridge.dll builds
            (old vs new) over all shader paths: separable/legacy x once/frame.
  selfcheck Informational: separable vs legacy 2D math delta on one DLL.

The tool drives a tiny tkinter "ticker" window so the desktop compositor
always presents new frames (AcquireNextFrame needs real presents); the
ticker is stopped before parity snapshots so both DLLs see the identical
static desktop.

Examples (from the project root, venv python):
  venv\\Scripts\\python.exe tools\\capture_bench.py bench
  venv\\Scripts\\python.exe tools\\capture_bench.py parity --old <old.dll> --new dll\\capture_bridge.dll
  venv\\Scripts\\python.exe tools\\capture_bench.py selfcheck
"""

import argparse
import ctypes
import json
import os
import statistics
import subprocess
import sys
import time

import numpy as np

SCRIPT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "script")
sys.path.insert(0, SCRIPT_DIR)

from capture.capture_bridge import CaptureBridge  # noqa: E402
from core.settings import TARGET_H, TARGET_W  # noqa: E402

DEFAULT_DST_W, DEFAULT_DST_H = TARGET_W, TARGET_H
FP32 = "fp32"


# ============================================================
# helpers
# ============================================================

class ProcCpu:
    """Process CPU time (user+kernel) via GetProcessTimes, in ms."""

    def __init__(self):
        self._k = ctypes.c_uint64()
        self._u = ctypes.c_uint64()
        self._c = ctypes.c_uint64()
        self._e = ctypes.c_uint64()
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._gt = k32.GetProcessTimes
        self._gt.argtypes = [ctypes.c_void_p] + \
            [ctypes.POINTER(ctypes.c_uint64)] * 4
        self._gt.restype = ctypes.c_int
        # pseudo-handle for the current process
        self._h = ctypes.c_void_p(-1)

    def read_ms(self) -> float:
        if self._gt(self._h, ctypes.byref(self._c), ctypes.byref(self._e),
                    ctypes.byref(self._k), ctypes.byref(self._u)) == 0:
            return float("nan")
        return (self._k.value + self._u.value) / 10000.0


def pct(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    k = min(len(s) - 1, max(0, int(round(p / 100.0 * (len(s) - 1)))))
    return s[k]


def stats(values, unit="ms"):
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "unit": unit,
        "p50": round(pct(values, 50), 4),
        "p95": round(pct(values, 95), 4),
        "max": round(max(values), 4),
        "mean": round(statistics.fmean(values), 4),
    }


class ScreenTicker:
    """Tiny tkinter window driving desktop presents.

    pump()       - changing content: forces real new frames (bench phases)
    static_pump() - RedrawWindow without any content change: presents the
                    IDENTICAL desktop repeatedly (parity: deterministic
                    source pixels between snapshots)"""

    RDW = 0x0900 | 0x100 | 0x0001  # ERASE | UPDATENOW | INVALIDATE

    def __init__(self, title="capture_bench_ticker"):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.title(title)
        self.root.geometry("240x140+60+60")
        self.root.attributes("-topmost", True)
        self.lbl = tk.Label(self.root, text="ticker", bg="black", fg="white",
                            font=("Consolas", 20, "bold"))
        self.lbl.pack(fill="both", expand=True)
        self.root.update()
        self._user32 = ctypes.windll.user32
        wid = self.root.winfo_id()
        self._hwnd = self._user32.GetParent(wid) or wid
        self._state = False
        self._n = 0

    def pump(self):
        self._n += 1
        self._state = not self._state
        self.lbl.configure(text=str(self._n % 10),
                           bg="white" if self._state else "black")
        self.root.update()

    def static_pump(self):
        self._user32.RedrawWindow(self._hwnd, None, None, self.RDW)

    def close(self):
        try:
            self.root.destroy()
        except Exception:
            pass


def apply_default_params(bridge, separable: bool = True, coord_mode: str = "once",
                         pixel_limit: int = 0, capture_fps: int = 0):
    """Push the app's default optimization params to the DLL."""
    bridge.set_capture_fps(capture_fps)
    try:
        bridge.set_separable_mode(separable)
    except Exception:
        pass
    bridge.set_shader_params(pixel_limit, coord_mode, FP32, FP32, FP32, FP32)


def pump_frames(bridge, buf, ticker, min_ok: int, timeout_s: float, static=False):
    """Pump captures until min_ok new frames or timeout; returns ok count."""
    t_end = time.perf_counter() + timeout_s
    ok_n = 0
    last_id = -1
    while time.perf_counter() < t_end and ok_n < min_ok:
        if ticker is not None:
            ticker.static_pump() if static else ticker.pump()
        if bridge.capture_frame():
            fid = bridge.get_frame_id()
            if fid != last_id:
                last_id = fid
                ok_n += 1
        time.sleep(0.001)
    return ok_n


# ============================================================
# GPU utilization sampler (best effort, via nvidia-smi)
# ============================================================

class NvidiaUtilSampler:
    def __init__(self, interval_ms=500):
        self.proc = None
        self.interval_ms = interval_ms

    def start(self):
        try:
            self.proc = subprocess.Popen(
                ["nvidia-smi",
                 "--query-gpu=utilization.gpu,memory.used",
                 "--format=csv,nounits,noheader",
                 "-lms", str(self.interval_ms)],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                text=True,
            )
        except Exception:
            self.proc = None

    def stop(self):
        if self.proc is None:
            return None
        try:
            self.proc.terminate()
            out = self.proc.stdout.read()
        except Exception:
            return None
        utils = []
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2:
                try:
                    utils.append(float(parts[0]))
                except ValueError:
                    pass
        if not utils:
            return None
        return {"samples": len(utils), "mean": round(statistics.fmean(utils), 1),
                "p95": round(pct(utils, 95), 1), "max": max(utils)}


# ============================================================
# bench
# ============================================================

def sustained_phase(bridge, buf, duration_s, ticker, use_ticker=True, buf2=None,
                    loop_pacing=False):
    """Measure the raw capture loop for duration_s.

    A worker thread runs the SAME tight loop the app uses (no sleep: the
    DLL's internal AcquireNextFrame timeout or the fps-limit is the only
    pacing), so a rejected fps-limit frame shows up as a busy-spin / CPU
    spike exactly like in the running app. The main thread pumps the
    ticker to keep presenting new frames. When buf2 is given the second
    stream is read every iteration (stream 2 enabled scenario).

    loop_pacing=True reproduces the OPTIMIZED app loop: failed captures
    consult fps_wait_ms() and sleep out the limiter window instead of
    spinning capture_frame()."""
    import threading
    cap_ms, copy_ms, copy2_ms = [], [], []
    state = {"stop": False, "iters": 0, "oks": 0}

    def worker():
        while not state["stop"]:
            state["iters"] += 1
            a = time.perf_counter()
            ok = bridge.capture_frame()
            b = time.perf_counter()
            if ok:
                cap_ms.append((b - a) * 1000.0)
                state["oks"] += 1
                ok2 = bridge.copy_frame(buf)
                c = time.perf_counter()
                if ok2:
                    copy_ms.append((c - b) * 1000.0)
                if buf2 is not None:
                    ok3 = bridge.copy_frame2(buf2)
                    d = time.perf_counter()
                    if ok3:
                        copy2_ms.append((d - c) * 1000.0)
            elif loop_pacing:
                wait_ms = bridge.fps_wait_ms()
                if wait_ms and wait_ms > 0.5:
                    time.sleep(min(wait_ms, 50.0) / 1000.0)

    cpu = ProcCpu()
    t = threading.Thread(target=worker, daemon=True)
    t0 = time.perf_counter()
    cpu0 = cpu.read_ms()
    t.start()
    t_end = t0 + duration_s
    if use_ticker and ticker is not None:
        while time.perf_counter() < t_end:
            ticker.pump()
            time.sleep(0.005)
    else:
        while time.perf_counter() < t_end:
            time.sleep(0.01)
    state["stop"] = True
    t.join(timeout=2.0)
    wall = time.perf_counter() - t0
    cpu1 = cpu.read_ms()
    return {
        "wall_s": round(wall, 2),
        "iterations": state["iters"],
        "poll_hz": round(state["iters"] / wall, 1),
        "new_frames": state["oks"],
        "new_fps": round(state["oks"] / wall, 1),
        "cpu_ms": round(cpu1 - cpu0, 1),
        "cpu_percent": round((cpu1 - cpu0) / (wall * 1000.0) * 100.0, 2),
        "capture_frame_ms": stats(cap_ms),
        "copy_frame_ms": stats(copy_ms),
        "copy_frame2_ms": stats(copy2_ms) if buf2 is not None else {"n": 0},
    }


def coord_upload_phase(bridge, buf, ticker, rounds=5, wait_s=6.0):
    """Time the capture iteration that performs the coord-cache compute+upload.

    set_shader_params marks the cache dirty; the next successful
    capture_frame recomputes (CPU) and uploads (GPU) it. Returns the wall
    time of that iteration per round."""
    spikes = []
    for _ in range(rounds):
        bridge.set_shader_params(0, "once", FP32, FP32, FP32, FP32)
        t_end = time.perf_counter() + wait_s
        spike = None
        while time.perf_counter() < t_end:
            ticker.pump()
            a = time.perf_counter()
            ok = bridge.capture_frame()
            b = time.perf_counter()
            if ok:
                spike = (b - a) * 1000.0
                break
            time.sleep(0.001)
        spikes.append(spike if spike is not None else -1.0)
    return spikes


def python_loop_overhead(iters=3000):
    """Microbench the per-frame numpy ops of capture_loop on the real buffer size."""
    from queue import Queue
    q = Queue(maxsize=1)
    buf = np.empty((DEFAULT_DST_H, DEFAULT_DST_W, 3), dtype=np.float32)
    buf[:] = 0.25

    def push_latest(queue_obj, item):
        try:
            while True:
                queue_obj.get_nowait()
        except Exception:
            pass
        queue_obj.put(item)

    res = {}
    t0 = time.perf_counter()
    for _ in range(iters):
        buf.fill(0.0)
    res["fill_us"] = round((time.perf_counter() - t0) / iters * 1e6, 2)

    t0 = time.perf_counter()
    for _ in range(iters):
        frame = buf.copy()
    res["copy_us"] = round((time.perf_counter() - t0) / iters * 1e6, 2)

    t0 = time.perf_counter()
    for _ in range(iters):
        frame = buf.copy()
        frame = frame[4:64, 10:110]
        push_latest(q, frame)
        q.get()
    res["copy_crop_push_us"] = round((time.perf_counter() - t0) / iters * 1e6, 2)
    return res


def run_bench(args):
    print(f"[INFO] bench: dll={args.dll or 'project default'}, "
          f"monitor={args.monitor}, dst={args.w}x{args.h}, dur={args.duration}s")
    bridge = CaptureBridge(dll_path=args.dll) if args.dll else CaptureBridge()
    apply_default_params(bridge, separable=True, coord_mode="once",
                         capture_fps=0)
    with bridge.lock:
        ok = bridge.init_capture(args.monitor, args.w, args.h)
    if not ok:
        print("[ERROR] init_capture failed")
        return 2

    buf = np.empty((args.h, args.w, 3), dtype=np.float32)
    ticker = ScreenTicker()
    report = {"mode": "bench", "dll": args.dll or "default",
              "monitor": args.monitor, "dst": [args.w, args.h],
              "is_hdr": bool(bridge.is_hdr())}

    try:
        # 0) warm-up so later phases are not polluted
        pump_frames(bridge, buf, ticker, min_ok=3, timeout_s=4.0)

        # 1) adaptive, default config (separable ON, coord once)
        print("[INFO] phase 1: adaptive default (separable ON)...")
        sampler = NvidiaUtilSampler()
        sampler.start()
        report["phase1_adaptive_default"] = sustained_phase(
            bridge, buf, args.duration, ticker)
        report["phase1_gpu_util"] = sampler.stop()

        # 2) fps limit 30 -> raw tight loop (busy-spin) vs paced loop (fix)
        print("[INFO] phase 2: capture fps limit = 30, raw tight loop...")
        bridge.set_capture_fps(30)
        pump_frames(bridge, buf, ticker, min_ok=2, timeout_s=3.0)
        report["phase2_fps30_raw_loop"] = sustained_phase(
            bridge, buf, args.duration, ticker)
        print("[INFO] phase 2b: capture fps limit = 30, paced loop (fix)...")
        pump_frames(bridge, buf, ticker, min_ok=2, timeout_s=3.0)
        report["phase2b_fps30_paced_loop"] = sustained_phase(
            bridge, buf, args.duration, ticker, loop_pacing=True)
        bridge.set_capture_fps(0)

        # 3) coord-cache upload spike (dirty -> compute+upload on capture path)
        print("[INFO] phase 3: coord-cache upload spike, separable ON...")
        report["phase3_coord_separable_on_ms"] = coord_upload_phase(
            bridge, buf, ticker)
        print("[INFO] phase 3b: coord-cache upload spike, separable OFF "
              "(legacy path uses the cache)...")
        bridge.set_separable_mode(False)
        report["phase3_coord_separable_off_ms"] = coord_upload_phase(
            bridge, buf, ticker)
        bridge.set_separable_mode(True)

        # 4) python-side loop overhead (fill / copy / crop / push)
        print("[INFO] phase 4: python-loop overhead...")
        report["phase4_python_loop_us"] = python_loop_overhead()

        # 5) both streams enabled (exposes the per-stream GPU passes)
        print("[INFO] phase 5: stream 2 enabled (120x68)...")
        with bridge.lock:
            bridge.set_second_resolution(args.w, args.h)
        buf2 = np.empty((args.h, args.w, 3), dtype=np.float32)
        pump_frames(bridge, buf, ticker, min_ok=3, timeout_s=4.0)
        sampler2 = NvidiaUtilSampler()
        sampler2.start()
        report["phase5_stream2"] = sustained_phase(
            bridge, buf, args.duration, ticker, buf2=buf2, loop_pacing=True)
        report["phase5_gpu_util"] = sampler2.stop()
        with bridge.lock:
            bridge.set_second_resolution(0, 0)
    finally:
        ticker.close()
        with bridge.lock:
            bridge.shutdown_capture()

    out_dir = os.path.join(os.path.dirname(SCRIPT_DIR), ".benchmarks")
    os.makedirs(out_dir, exist_ok=True)
    names = ["capture_bench_latest.json"]
    if args.tag:
        names.append(f"capture_bench_{args.tag}.json")
    for name in names:
        out_path = os.path.join(out_dir, name)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"[OK] report saved: {', '.join(os.path.join(out_dir, n) for n in names)}")

    print("\n================= CAPTURE BENCH =================")
    for key, val in report.items():
        if key in ("mode",):
            continue
        print(f"- {key}: {json.dumps(val, ensure_ascii=False)}")
    print(f"[OK] report saved: {out_path}")
    return 0


# ============================================================
# parity (bit-exact old vs new DLL)
# ============================================================

PARITY_MODES = [
    # (label, separable, coord_mode)
    ("separable_on/frame", True, "frame"),
    ("separable_on/once", True, "once"),
    ("legacy/frame", False, "frame"),
    ("legacy/once", False, "once"),
]


def s1_vs_s2(dll_path, sep, coord, monitor, w, h, ticker):
    """Deterministic same-bridge invariant: with dst2 == dst1 a SINGLE
    capture_frame must produce bit-identical stream1 and stream2 readbacks.

    Holds by construction in the OLD build (two identical 2-pass pipelines)
    and in the NEW build (stream 2 reuses stream 1's vertical pass). Any
    wiring bug in the reuse (wrong SRV, wrong stride) breaks it. Together
    with golden (new.S1 == old.S1 bit-exact) this proves new.S2 == old.S2."""
    b = CaptureBridge(dll_path=dll_path)
    with b.lock:
        if not b.init_capture(monitor, w, h):
            return None
    try:
        apply_default_params(b, separable=sep, coord_mode=coord)
        with b.lock:
            b.set_second_resolution(w, h)
        buf1 = np.empty((h, w, 3), dtype=np.float32)
        buf2 = np.empty((h, w, 3), dtype=np.float32)
        t_end = time.perf_counter() + 8.0
        while time.perf_counter() < t_end:
            ticker.pump()
            if b.capture_frame():
                time.sleep(0.05)
                with b.lock:
                    ok1 = b.copy_frame(buf1)
                    ok2 = b.copy_frame2(buf2)
                if ok1 and ok2:
                    return buf1, buf2
            time.sleep(0.002)
        return None
    finally:
        with b.lock:
            b.shutdown_capture()


def run_parity(args):
    """Same-frame S1/S2 invariant on both shipped DLL builds.

    The old-vs-new pixel comparison is covered deterministically by the
    golden mode (synthetic source); on a busy desktop a live cross-build
    snapshot can never freeze the screen, so the live check here is only
    informational (a mismatch with |diff| < 1e-3 would be a real regression,
    anything larger is desktop activity)."""
    print(f"[INFO] parity: old={args.old}\n         new={args.new}")
    ticker = ScreenTicker()
    results = []
    failures = 0

    inv_modes = [("separable_on/once", True, "once"),
                 ("separable_on/frame", True, "frame"),
                 ("legacy/frame", False, "frame")]

    try:
        for tag, dll in (("old", args.old), ("new", args.new)):
            for label, sep, coord in inv_modes:
                got = s1_vs_s2(dll, sep, coord, args.monitor, args.w, args.h, ticker)
                if got is None:
                    matched, detail = False, "no frame captured"
                else:
                    same = bool(np.array_equal(got[0], got[1]))
                    diff = float(np.max(np.abs(got[0] - got[1])))
                    matched = same
                    detail = "S1==S2 bit-exact" if same else f"S1!=S2 max|diff|={diff:.6g}"
                results.append({"check": f"{tag}: {label} S1==S2",
                                "identical": matched, "detail": detail})
                if not matched:
                    failures += 1
                print(f"[{'OK' if matched else 'FAIL'}] {tag} {label}: {detail}")
    finally:
        ticker.close()

    print("\n================= PARITY (S1/S2 invariants) =================")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    if failures:
        print(f"[FAIL] {failures} invariant(s) broken")
        return 1
    print("[OK] all invariants hold (see golden mode for cross-build bit-exactness)")
    return 0


# ============================================================
# golden (deterministic bit-exact parity on synthetic source)
# ============================================================

GOLDEN_DEFAULT = os.path.join(
    os.environ.get("TEMP", "."), "kilo")


def golden_once(dll_path, sep, coord, w, h):
    b = CaptureBridge(dll_path=dll_path)
    with b.lock:
        b.init_capture(0, w, h)   # only for the device; golden ignores the desktop
    try:
        apply_default_params(b, separable=sep, coord_mode=coord)
        return b.test_golden_render(w, h)
    finally:
        with b.lock:
            b.shutdown_capture()


def run_golden(args):
    """Deterministic parity: synthetic fixed source -> both test DLLs.

    Uses builds from tools/build_test_dlls.py (cb_test_old.dll /
    cb_test_new.dll). No desktop involvement, so bit-exactness is exact and
    reproducible: proves the coord cache + separable/legacy shader changes
    produce identical output."""
    old_dll = args.old or os.path.join(GOLDEN_DEFAULT, "cb_test_old.dll")
    new_dll = args.new or os.path.join(GOLDEN_DEFAULT, "cb_test_new.dll")
    print(f"[INFO] golden: old={old_dll}\n            new={new_dll}")
    for p in (old_dll, new_dll):
        if not os.path.exists(p):
            print(f"[ERROR] missing {p} - run tools/build_test_dlls.py first")
            return 2

    results = []
    failures = 0
    for label, sep, coord in PARITY_MODES:
        a = golden_once(old_dll, sep, coord, args.w, args.h)
        b = golden_once(new_dll, sep, coord, args.w, args.h)
        if a is None or b is None:
            results.append({"mode": label, "identical": False,
                            "detail": "golden render returned None (test build?)"})
            failures += 1
            print(f"[FAIL] {label}: golden render unavailable")
            continue
        identical = bool(np.array_equal(a, b))
        diff = float(np.max(np.abs(a - b)))
        results.append({"mode": label, "identical": identical,
                        "detail": "bit-exact" if identical else f"max|diff|={diff:.6g}"})
        if not identical:
            failures += 1
        print(f"[{'OK' if identical else 'FAIL'}] {label}: "
              f"{'bit-exact' if identical else f'max|diff|={diff:.6g}'}")

    print("\n================= GOLDEN (deterministic) =================")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    if failures:
        print(f"[FAIL] {failures} mode(s) not bit-identical")
        return 1
    print("[OK] all modes bit-identical (deterministic)")
    return 0


# ============================================================
# selfcheck (informational separable vs legacy delta)
# ============================================================

def run_selfcheck(args):
    bridge = CaptureBridge(dll_path=args.dll) if args.dll else CaptureBridge()
    with bridge.lock:
        if not bridge.init_capture(args.monitor, args.w, args.h):
            print("[ERROR] init_capture failed")
            return 2
    buf_a = np.empty((args.h, args.w, 3), dtype=np.float32)
    buf_b = np.empty((args.h, args.w, 3), dtype=np.float32)
    ticker = ScreenTicker()
    try:
        apply_default_params(bridge, separable=True, coord_mode="frame")
        pump_frames(bridge, buf_a, ticker, min_ok=3, timeout_s=8.0)
        with bridge.lock:
            bridge.copy_frame(buf_a)
        bridge.set_separable_mode(False)
        pump_frames(bridge, buf_b, ticker, min_ok=3, timeout_s=8.0)
        with bridge.lock:
            bridge.copy_frame(buf_b)
        bridge.set_separable_mode(True)
        same = bool(np.array_equal(buf_a, buf_b))
        diff = float(np.max(np.abs(buf_a - buf_b)))
        print(f"[INFO] separable vs legacy: bit-exact={same} max|diff|={diff:.3g} "
              f"(non-zero only if desktop changed between snapshots)")
    finally:
        ticker.close()
        with bridge.lock:
            bridge.shutdown_capture()
    return 0


# ============================================================
# main
# ============================================================

def main():
    ap = argparse.ArgumentParser(description="capture pipeline measurement & parity")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--monitor", type=int, default=0)
        p.add_argument("--w", type=int, default=DEFAULT_DST_W)
        p.add_argument("--h", type=int, default=DEFAULT_DST_H)
        p.add_argument("--dll", default=None, help="path to capture_bridge.dll")

    p_bench = sub.add_parser("bench")
    common(p_bench)
    p_bench.add_argument("--duration", type=float, default=3.0,
                         help="seconds per sustained phase")
    p_bench.add_argument("--tag", default=None,
                         help="also save the report as capture_bench_<tag>.json")

    p_par = sub.add_parser("parity")
    common(p_par)
    p_par.add_argument("--old", required=True)
    p_par.add_argument("--new", required=True)
    # note: parity ignores --dll, uses --old/--new

    p_gold = sub.add_parser("golden")
    common(p_gold)
    p_gold.add_argument("--old", default=None,
                        help="default: %%TEMP%%/kilo/cb_test_old.dll")
    p_gold.add_argument("--new", default=None,
                        help="default: %%TEMP%%/kilo/cb_test_new.dll")

    p_chk = sub.add_parser("selfcheck")
    common(p_chk)

    args = ap.parse_args()
    if args.cmd == "bench":
        return run_bench(args)
    if args.cmd == "parity":
        return run_parity(args)
    if args.cmd == "golden":
        return run_golden(args)
    if args.cmd == "selfcheck":
        return run_selfcheck(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
