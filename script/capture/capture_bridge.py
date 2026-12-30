"""
Module for working with capture_bridge.dll

Thin ctypes facade over the DLL. Responsibilities:
  * owns the single lock shared by every thread that touches the DLL
    (``CaptureBridge.lock``; ``app.dll_lock`` points at the same object)
  * hides the C ABI details (argtypes/restype setup, pointer marshalling)
    so callers pass plain float32 numpy arrays
"""

import ctypes
import threading

import numpy as np

# Import path utilities
from path_utils import get_dll_path

# Configuration constants (embedded - no external config file)
TARGET_W = 120
TARGET_H = 68

_FLOAT_PTR = ctypes.POINTER(ctypes.c_float)


class CaptureBridge:
    """Thread-safe facade for the capture_bridge.dll"""

    def __init__(self, dll_path: str = None):
        # Single persistent lock, created exactly once and owned by the
        # bridge: the capture thread, GUI handlers and the restart worker
        # all share this one instance.
        self.lock = threading.Lock()

        # Separable 2-pass API is optional (old DLL builds may lack it)
        self._has_separable = False

        # fps_limit_wait_ms is optional (old DLL builds may lack it)
        self._has_fps_wait = False

        # test_golden_render exists only in the deterministic test builds
        # produced by tools/build_test_dlls.py
        self._has_golden = False

        self.dll = None

        # Path to DLL (override is used by the benchmark/parity tooling)
        if dll_path is None:
            dll_path = get_dll_path()

        try:
            self.dll = ctypes.CDLL(dll_path)
            self._setup_functions()
            print(f"[OK] Capture bridge loaded: {dll_path}")
        except Exception as e:
            print(f"[ERROR] Failed to load capture bridge: {e}")
            raise

    # ------------------------------------------------------------------
    # ABI setup
    # ------------------------------------------------------------------
    def _setup_functions(self):
        """Setup function argument types and return values"""

        # init_capture
        self.dll.init_capture.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int]
        self.dll.init_capture.restype = ctypes.c_bool

        # capture_frame
        self.dll.capture_frame.argtypes = []
        self.dll.capture_frame.restype = ctypes.c_bool

        # set_capture_fps (0 = без лимита, адаптивно)
        self.dll.set_capture_fps.argtypes = [ctypes.c_int]
        self.dll.set_capture_fps.restype = None

        # fps_limit_wait_ms (optional — old DLL may not export it)
        try:
            self.dll.fps_limit_wait_ms.argtypes = []
            self.dll.fps_limit_wait_ms.restype = ctypes.c_double
            self._has_fps_wait = True
        except (AttributeError, OSError):
            pass  # old DLL without the limiter-wait helper

        # test_golden_render (test harness builds only)
        try:
            self.dll.test_golden_render.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.c_int
            ]
            self.dll.test_golden_render.restype = ctypes.c_bool
            self._has_golden = True
        except (AttributeError, OSError):
            pass

        # copy_frame
        self.dll.copy_frame.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.dll.copy_frame.restype = ctypes.c_bool

        # get_frame_size_bytes
        self.dll.get_frame_size_bytes.argtypes = []
        self.dll.get_frame_size_bytes.restype = ctypes.c_int

        # get_frame_id
        self.dll.get_frame_id.argtypes = []
        self.dll.get_frame_id.restype = ctypes.c_ulonglong

        # is_hdr
        self.dll.is_hdr.argtypes = []
        self.dll.is_hdr.restype = ctypes.c_bool

        # shutdown_capture
        self.dll.shutdown_capture.argtypes = []
        self.dll.shutdown_capture.restype = None

        # set_second_resolution
        self.dll.set_second_resolution.argtypes = [ctypes.c_int, ctypes.c_int]
        self.dll.set_second_resolution.restype = None

        # copy_frame2
        self.dll.copy_frame2.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.dll.copy_frame2.restype = ctypes.c_bool

        # get_frame_size_bytes2
        self.dll.get_frame_size_bytes2.argtypes = []
        self.dll.get_frame_size_bytes2.restype = ctypes.c_int

        # set_shader_params
        self.dll.set_shader_params.argtypes = [
            ctypes.c_int,  # max_samples
            ctypes.c_int,  # coord_mode
            ctypes.c_int,  # prec_coord
            ctypes.c_int,  # prec_weights
            ctypes.c_int,  # prec_color
            ctypes.c_int,  # prec_accum
        ]
        self.dll.set_shader_params.restype = None

        # set_separable_mode (optional — old DLL may not export it)
        try:
            self.dll.set_separable_mode.argtypes = [ctypes.c_int]
            self.dll.set_separable_mode.restype = None
            self.dll.get_separable_mode.argtypes = []
            self.dll.get_separable_mode.restype = ctypes.c_int

            self._has_separable = True
        except (AttributeError, OSError):
            pass  # old DLL without separable API

    # ------------------------------------------------------------------
    # Stream 1
    # ------------------------------------------------------------------
    def init_capture(self, monitor_index: int, width: int, height: int) -> bool:
        """Initialize screen capture"""
        return self.dll.init_capture(monitor_index, width, height)

    def capture_frame(self) -> bool:
        """Capture frame"""
        return self.dll.capture_frame()

    def set_capture_fps(self, fps: int):
        """Set max capture FPS (0 = no limit, adaptive)"""
        try:
            self.dll.set_capture_fps(int(fps) if fps and int(fps) > 0 else 0)
        except Exception as e:
            print(f"[WARN] set_capture_fps error: {e}")

    def fps_wait_ms(self) -> float:
        """Milliseconds until the DLL's fps limiter allows the next frame.

        0 when adaptive (no limit) or when the limiter is ready. The capture
        loop uses this to sleep instead of busy-spinning capture_frame() when
        the limiter rejects a frame. Old DLLs return 0 (no-op).
        """
        if not self._has_fps_wait:
            return 0.0
        try:
            return self.dll.fps_limit_wait_ms()
        except Exception:
            return 0.0

    def test_golden_render(self, width: int, height: int):
        """Render the fixed synthetic golden source through the active
        pipeline (deterministic test builds only; None on production DLLs).
        """
        if not self._has_golden:
            return None
        buf = np.empty((height, width, 3), dtype=np.float32)
        ok = self.dll.test_golden_render(
            buf.ctypes.data, width, height
        )
        return buf if ok else None

    def copy_frame(self, buffer: np.ndarray) -> bool:
        """Copy the frame into a float32 numpy array (H, W, 3, C-contiguous)"""
        return self.dll.copy_frame(buffer.ctypes.data, buffer.nbytes)

    def get_frame_size_bytes(self) -> int:
        """Get frame size in bytes"""
        return self.dll.get_frame_size_bytes()

    def get_frame_id(self) -> int:
        """Get current frame ID"""
        return self.dll.get_frame_id()

    def is_hdr(self) -> bool:
        """Check if content is HDR"""
        return self.dll.is_hdr()

    def shutdown_capture(self):
        """Stop capture"""
        try:
            self.dll.shutdown_capture()
        except Exception as e:
            print(f"[WARN] Shutdown capture error: {e}")

    # ------------------------------------------------------------------
    # Stream 2
    # ------------------------------------------------------------------
    def set_second_resolution(self, width: int, height: int):
        """Set resolution for second stream"""
        try:
            self.dll.set_second_resolution(width, height)
        except Exception as e:
            print(f"[WARN] Set second resolution error: {e}")

    def copy_frame2(self, buffer: np.ndarray) -> bool:
        """Copy the frame for second stream into a float32 numpy array"""
        return self.dll.copy_frame2(buffer.ctypes.data, buffer.nbytes)

    def get_frame_size_bytes2(self) -> int:
        """Get frame size (bytes) for second stream"""
        return self.dll.get_frame_size_bytes2()

    # ------------------------------------------------------------------
    # Shader runtime params
    # ------------------------------------------------------------------
    def set_shader_params(self, pixel_limit: int, coord_mode: str,
                          prec_coord: str, prec_weights: str,
                          prec_color: str, prec_accum: str):
        """
        Set shader runtime parameters.

        Args:
            pixel_limit: 0 = unlimited, >0 = max total source pixels to sample
            coord_mode: "frame" (recalc each frame) or "once" (cache)
            prec_coord: "fp32" or "fp16"
            prec_weights: "fp32" or "fp16"
            prec_color: "fp32" or "fp16"
            prec_accum: "fp32" or "fp16"
        """
        try:
            limit = max(0, int(pixel_limit))
            coord = 1 if coord_mode == "once" else 0
            pc = 1 if prec_coord == "fp16" else 0
            pw = 1 if prec_weights == "fp16" else 0
            pcl = 1 if prec_color == "fp16" else 0
            pa = 1 if prec_accum == "fp16" else 0
            self.dll.set_shader_params(limit, coord, pc, pw, pcl, pa)
        except Exception as e:
            print(f"[WARN] set_shader_params error: {e}")

    def set_separable_mode(self, enable: bool):
        """
        Enable/disable separable 2-pass pipeline in real-time.
        When enabled: box filter splits into 2 1D passes (no warp divergence).
        Result is identical; quality is preserved.
        No-op if the DLL build doesn't support it (old DLL).
        """
        if not self._has_separable:
            return
        try:
            self.dll.set_separable_mode(1 if enable else 0)
            print(f"[OK] Separable mode: {'ON' if enable else 'OFF'}")
        except Exception as e:
            print(f"[WARN] set_separable_mode error: {e}")

    def get_separable_mode(self) -> bool:
        """Get current separable mode state"""
        if not self._has_separable:
            return True
        try:
            return self.dll.get_separable_mode() != 0
        except Exception:
            return True

    def __del__(self):
        """Best-effort cleanup when the bridge is garbage collected"""
        try:
            if self.dll:
                self.dll.shutdown_capture()
        except Exception:
            pass


