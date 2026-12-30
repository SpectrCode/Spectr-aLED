"""
WLED Manager — WLED device registry and UI list, network scan,
per-module OFF-mode colors and background ping monitoring.

Extracted from main.py (the ~1200-line WLED section):
  - ping / scan / add / remove devices
  - OFF-mode colors (off-color) push + color picker windows
  - update_wled_list (the WLED device list panel)
  - WLED ping thread (online status)

The manager keeps a reference to the app object and delegates UI /
pipeline operations back to it (root, colors, device list widgets,
rebuild_master_mapping, toggle_stream, load_mapping_for_device, ...).
"""

import json
import socket
import threading
import time
import tkinter as tk
import urllib.request

# === WLED OFF-MODE COLOR WINDOW (per-module color picker) ===
try:
    from network.wled_color_window import WLEDColorWindow
    WLED_COLOR_WINDOW_AVAILABLE = True
except Exception:
    WLEDColorWindow = None
    WLED_COLOR_WINDOW_AVAILABLE = False

# Configuration constant
DEFAULT_LED_COUNT = 2048


# === HOST ONLINE CHECKER ===
def is_host_online(host: str, port: int = 80, timeout: float = 0.3) -> bool:
    """
    Fast check if host is online using TCP socket connection.
    Returns True if connected within timeout, False otherwise.

    Args:
        host: IP address or hostname
        port: Port to check (default 80 for HTTP)
        timeout: Connection timeout in seconds (default 0.3)

    Returns:
        bool: True if host is reachable, False otherwise
    """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception:
        return False


def set_wled_ddp_mode(ip: str, keep_last_frame: bool = True) -> bool:
    """Switch WLED to DDP mode with fast online check"""
    # Fast check if host is online using TCP socket (0.3s timeout)
    if not is_host_online(ip, port=80, timeout=0.3):
        print(f"[ERROR] WLED connection failed: {ip} (device offline)")
        return False

    payload = {
        "on": True,
        "bri": 255,
        "transition": 0,
        "live": True,
        "nl": {"on": False},
        "lor": 0
    }

    if not keep_last_frame:
        payload["seg"] = [{
            "id": 0,
            "fx": 0,
            "col": [[10, 10, 10]]
        }]

    req = urllib.request.Request(
        f"http://{ip}/json/state",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        urllib.request.urlopen(req, timeout=1)
        print(f"[OK] WLED {ip} switched to DDP mode")
        return True
    except Exception as e:
        print(f"[ERROR] WLED connection failed: {ip}")
        print(e)
        return False


def restore_wled(ip: str):
    """Restore normal WLED operation mode with fast online check"""
    # Fast check if host is online using TCP socket (0.3s timeout)
    if not is_host_online(ip, port=80, timeout=0.3):
        return

    payload = {
        "live": False,
        "on": True,
        "bri": 255,
        "transition": 0,
        "seg": [{
            "id": 0,
            "fx": 0,
            "col": [[10, 10, 10]]
        }]
    }

    req = urllib.request.Request(
        f"http://{ip}/json/state",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        urllib.request.urlopen(req, timeout=1)
    except Exception as e:
        print(f"[WARN] Failed to restore WLED {ip}: {e}")



class WLEDManager:
    """WLED device manager: registry, scan, OFF colors, ping, UI list.

    Lives alongside the app (main.py) — all UI widgets and pipeline
    state stay on the app side, this object owns the WLED-specific
    bookkeeping and the device list panel.
    """

    def __init__(self, app, sacn_available: bool = False, sacn_device_modes=None):
        self.app = app
        # Shared device registry: the SAME list object as main.WLED_DEVICES
        # (append/pop/clear on either side is visible to both)
        self.devices = app.WLED_DEVICES
        # Discovered devices from scan: ["192.168.x.y (Name)", ...]
        self.discovered = []
        # Per-module OFF-mode color (color picker window):
        # ip -> {"r": 0-255, "g": 0-255, "b": 0-255, "bri": 0-255}
        # default (10,10,10) == the old fixed 10/10/10 OFF residual
        self.off_colors = {}
        # Open color-picker windows: ip -> WLEDColorWindow (one per module)
        self.color_windows = {}
        # Throttled real-time WLED color pushes: ip -> {"busy": bool, "pending": (r,g,b,bri)}
        self._off_color_send_state = {}
        # Ping monitoring (background thread)
        self._ping_thread_running = False
        self._ping_stop_event = threading.Event()
        # E1.31 sACN registry (injected from main.py)
        self.sacn_available = sacn_available
        self.sacn_device_modes = sacn_device_modes

    # =========================
    # DEVICE INFO / PING
    # =========================

    def get_wled_name(self, ip: str) -> str:
        """Get WLED device name with fast online check"""
        # Fast check if host is online using TCP socket
        if not is_host_online(ip, port=80, timeout=0.3):
            return "WLED"

        try:
            with urllib.request.urlopen(f"http://{ip}/json/info", timeout=1) as r:
                data = json.loads(r.read().decode())
                return data.get("name", "WLED")
        except:
            return "WLED"

    def ping_wled_device(self, ip: str) -> bool:
        """
        Check if WLED device is online using fast socket check first.
        Returns True if reachable, False otherwise.
        """
        # Fast check if host is online using TCP socket (0.3s timeout)
        if not is_host_online(ip, port=80, timeout=0.3):
            return False

        try:
            with urllib.request.urlopen(f"http://{ip}/json/info", timeout=1) as r:
                data = json.loads(r.read().decode())
                return "name" in data or "WLED" in str(data)
        except:
            return False

    def get_wled_led_count(self, ip: str) -> int:
        """Get number of LEDs on device with fast online check"""
        # Fast check if host is online using TCP socket (0.3s timeout)
        if not is_host_online(ip, port=80, timeout=0.3):
            return DEFAULT_LED_COUNT

        try:
            with urllib.request.urlopen(f"http://{ip}/json/info", timeout=1) as r:
                data = json.loads(r.read().decode())
                return data.get("leds", {}).get("count", DEFAULT_LED_COUNT)
        except:
            return DEFAULT_LED_COUNT


    # =========================
    # SCAN / ADD DEVICES
    # =========================

    def scan_wled_devices(self):
        """Scan WLED devices"""
        print("[INFO] Async scanning WLED devices...")

        import asyncio
        import ipaddress

        def get_local_ips():
            ips = set()

            hostname = socket.gethostname()
            try:
                for ip in socket.gethostbyname_ex(hostname)[2]:
                    if ip.startswith("192.168."):
                        ips.add(ip)
            except:
                pass

            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                ips.add(s.getsockname()[0])
                s.close()
            except:
                pass

            return ips

        def build_subnets():
            subnets = set()

            for ip in get_local_ips():
                try:
                    net = ipaddress.ip_network(ip + "/24", strict=False)
                    base = str(net.network_address).rsplit(".", 1)[0]
                    subnets.add(base)
                except:
                    pass

            subnets.add("192.168.1")
            subnets.add("192.168.137")

            return list(subnets)

        async def check_ip(ip, semaphore):
            url = f"http://{ip}/json/info"

            async with semaphore:
                try:
                    reader, writer = await asyncio.wait_for(
                        asyncio.open_connection(ip, 80),
                        timeout=0.3
                    )

                    request = (
                        f"GET /json/info HTTP/1.1\r\n"
                        f"Host: {ip}\r\n"
                        f"Connection: close\r\n\r\n"
                    )

                    writer.write(request.encode())
                    await writer.drain()

                    data = await asyncio.wait_for(reader.read(512), timeout=0.3)

                    writer.close()
                    await writer.wait_closed()

                    if b"WLED" in data or b"name" in data:
                        try:
                            text = data.decode(errors="ignore")
                            name = "WLED"

                            if '"name":"' in text:
                                name = text.split('"name":"')[1].split('"')[0]

                            return f"{ip} ({name})"
                        except:
                            return f"{ip} (WLED)"

                except:
                    return None

        async def scan():
            subnets = build_subnets()
            print("[INFO] Subnets:", subnets)

            tasks = []
            semaphore = asyncio.Semaphore(100)

            for base in subnets:
                for i in range(1, 255):
                    ip = f"{base}.{i}"
                    tasks.append(check_ip(ip, semaphore))

            results = await asyncio.gather(*tasks)

            return [r for r in results if r]

        def run_async():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            results = loop.run_until_complete(scan())
            loop.close()

            self.discovered = results
            self._refresh_wled_combo_display()

            print("[INFO] Found:", results)

        threading.Thread(target=run_async, daemon=True).start()


    def _refresh_wled_combo_display(self):
        """Update the WLED search combo to show [ADDED] marker for devices already in WLED_DEVICES"""
        if not self.discovered:
            return
        # Qt shell mode (F2.1): the Tk combo was never built. The Qt page
        # renders the discovered dropdown from WLEDManager.discovered via the
        # bridge instead — skip the Tk refresh silently.
        combo = getattr(self.app, "wled_ip_combo", None)
        if combo is None:
            return

        added_ips = {dev["ip"] for dev in self.devices}
        updated_values = []

        for entry in self.discovered:
            # entry looks like "192.168.1.100 (My WLED)"
            ip = entry.split(" ")[0]
            if ip in added_ips:
                updated_values.append(f"{entry}  ✓ ADDED")
            else:
                # Strip any stale "✓ ADDED" marker
                cleaned = entry.replace("  ✓ ADDED", "").rstrip()
                updated_values.append(cleaned)

        combo["values"] = updated_values

        # Preserve current selection if possible
        current_val = self.app.wled_ip_var.get().strip()
        if current_val:
            for idx, v in enumerate(updated_values):
                if v.startswith(current_val.split(" ")[0]):
                    combo.current(idx)
                    break
        elif updated_values:
            combo.current(0)

    def add_wled_device_from_input(self):
        """Add WLED device from input"""
        raw = self.app.wled_ip_var.get().strip()
        ip = raw.split(" ")[0]

        if not ip:
            print("Enter IP")
            return

        if any(dev["ip"] == ip for dev in self.devices):
            print(f"[WARN] WLED {ip} already added")
            return

        # Get device name first
        name = self.get_wled_name(ip)

        # Add device without DDP mode (will switch to DDP when mapping is loaded)
        new_device = {
            "ip": ip,
            "name": name,
            "mapping": None,
            "offset": 0,
            "length": 0,
            "stream": 1,
            "online": False,  # Default status
            "protocol": "DDP",  # Default protocol
        }

        self.devices.append(new_device)

        self.app.rebuild_master_mapping()
        self.update_wled_list()
        self._refresh_wled_combo_display()

        print(f"WLED ADDED: {ip} ({name}) - waiting for mapping")

    def test_wled_device(self, ip: str, led_count_unused=None):
        """Test WLED device"""
        def send_json_color(r: int, g: int, b: int):
            payload = {
                "on": True,
                "bri": 255,
                "live": False,
                "seg": [{
                    "id": 0,
                    "fx": 0,
                    "col": [[r, g, b]]
                }]
            }

            req = urllib.request.Request(
                f"http://{ip}/json/state",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"},
                method="POST"
            )

            urllib.request.urlopen(req, timeout=2)

        def run():
            try:
                send_json_color(255, 0, 0)
                time.sleep(1)

                send_json_color(0, 255, 0)
                time.sleep(1)

                send_json_color(0, 0, 255)
                time.sleep(1)

                # Return the color selected in settings (stored OFF-mode
                # color of this module, 10,10,10 only if never set)
                self._send_off_color_sync(ip)

            except Exception as e:
                print("[TEST ERROR]", e)

        threading.Thread(target=run, daemon=True).start()


    # =========================
    # PER-MODULE OFF-MODE COLOR (picker window + real-time WLED push)
    # =========================

    def _get_off_color(self, ip):
        """Return (r, g, b, bri) 0-255 stored for the module; default (10,10,10,255)."""
        c = self.off_colors.get(ip)
        if not c:
            return (10, 10, 10, 255)
        return (c["r"], c["g"], c["b"], c["bri"])

    def _send_off_color_to_wled(self, ip: str, r: int, g: int, b: int, bri: int):
        """POST the color state to the WLED JSON API (off-mode: live disabled).

        Хранимые (r, g, b) — итоговый цвет. WLED сам масштабирует цвет
        яркостью (color × bri / 255), поэтому отправляем базовый цвет
        base = final × 255 / bri — яркость просто делит тензор цвета,
        двойного затемнения нет.
        """
        bcl = max(1, min(255, int(bri)))
        col = [int(round(min(255.0, c * 255.0 / bcl))) for c in (r, g, b)]
        payload = {
            "on": True,
            "bri": max(0, min(255, int(bri))),
            "live": False,
            "seg": [{
                "id": 0,
                "fx": 0,
                "col": [col]
            }]
        }
        req = urllib.request.Request(
            f"http://{ip}/json/state",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        urllib.request.urlopen(req, timeout=2)

    def _push_off_color(self, ip: str):
        """Send the stored OFF-mode color of one module to the WLED, in real time.

        Throttled: fast consecutive changes collapse into the latest value,
        so the last state always reaches the device. Runs in a background thread.
        """
        r, g, b, bri = self._get_off_color(ip)
        st = self._off_color_send_state.setdefault(ip, {"busy": False, "pending": None})
        st["pending"] = (r, g, b, bri)
        if st["busy"]:
            return  # worker will pick up the latest value
        st["busy"] = True

        def worker():
            try:
                while True:
                    p = st["pending"]
                    if p is None:
                        break
                    st["pending"] = None
                    try:
                        # Fast online check: skip offline modules in ~0.3s
                        # instead of burning the full urlopen timeout
                        if not is_host_online(ip, port=80, timeout=0.3):
                            print(f"[SKIP] WLED {ip} is offline - OFF-mode color not applied")
                            continue
                        self._send_off_color_to_wled(ip, *p)
                        print(f"[OK] OFF-mode color applied to WLED {ip}: "
                              f"rgb({p[0]},{p[1]},{p[2]}) bri={p[3]}")
                    except Exception as e:
                        print(f"[COLOR ERROR] Failed to set OFF color on WLED {ip}: {e}")
            finally:
                st["busy"] = False

        threading.Thread(target=worker, daemon=True).start()

    def _send_off_color_sync(self, ip: str):
        """Send the stored (settings) OFF-mode color to the WLED synchronously.

        Used on situations where the color must be guaranteed to reach the
        device (test finished, module removed, application closing) — unlike
        _push_off_color, this runs in the current thread, so the send is
        complete before the caller continues (e.g. process exit).
        """
        # Fast online check: skip offline modules in ~0.3s instead of
        # burning the full urlopen timeout (2s+, up to ~20s on Windows)
        if not is_host_online(ip, port=80, timeout=0.3):
            print(f"[SKIP] WLED {ip} is offline - settings color not applied")
            return
        try:
            r, g, b, bri = self._get_off_color(ip)
            self._send_off_color_to_wled(ip, r, g, b, bri)
            print(f"[OK] Settings color applied to WLED {ip}: "
                  f"rgb({r},{g},{b}) bri={bri}")
        except Exception as e:
            print(f"[COLOR ERROR] Failed to set OFF color on WLED {ip}: {e}")


    def _iter_all_wled_ips(self):
        """Yield unique IPs of every known WLED module (devices, stored
        colors, open color windows) without duplicates."""
        seen = set()
        for d in self.devices:
            ip = d["ip"]
            if ip and ip not in seen:
                seen.add(ip)
                yield ip
        for ip in self.off_colors:
            if ip not in seen:
                seen.add(ip)
                yield ip
        for ip in self.color_windows:
            if ip not in seen:
                seen.add(ip)
                yield ip

    def _apply_settings_color_to_all_wled(self):
        """Push the stored (settings) color to EVERY WLED module.

        Called on app exit / removal / any situation where the device must
        end up in the user-selected state.

        Sends run in parallel (one thread per module) so that a batch of
        modules costs the time of the slowest SINGLE module, not the sum
        of all of them. Offline modules are skipped after a fast 0.3s TCP
        probe, so dead IPs never block shutdown.
        """
        ips = list(self._iter_all_wled_ips())
        if not ips:
            return

        def _apply_one(ip):
            try:
                restore_wled(ip)  # normal mode, live off (has own fast check)
            except Exception:
                pass
            self._send_off_color_sync(ip)

        from concurrent.futures import ThreadPoolExecutor
        max_workers = max(1, min(16, len(ips)))
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            list(pool.map(_apply_one, ips))

    def _on_wled_color_change(self, ip: str, r: int, g: int, b: int, bri: int):
        """Real-time callback from the per-module color picker window."""
        self.off_colors[ip] = {"r": int(r), "g": int(g), "b": int(b), "bri": int(bri)}
        dev = next((d for d in self.devices if d["ip"] == ip), None)
        mode = dev.get("mode", "stream") if dev else "stream"
        win = self.color_windows.get(ip)
        if mode == "off":
            # OFF mode: the color reaches the WLED immediately
            self._push_off_color(ip)
            msg, fg = "Applied to WLED (OFF)", self.app.colors["success"]
        else:
            # other modes: stored, will be applied when OFF mode is enabled
            msg, fg = "Stored — applies on OFF", self.app.colors["text_dim"]
        if win is not None:
            try:
                win.status_lbl.config(text=msg, fg=fg)
            except Exception:
                pass

    def apply_color_to_all_wled(self, r: int, g: int, b: int, bri: int,
                               exclude_ip=None):
        """'Apply to All' from the color window: store the color for all
        WLED modules, update all open color picker windows (except the
        one the command came from) and push to OFF-mode modules now."""
        ips = []
        for d in self.devices:
            ip = d["ip"]
            if ip and ip not in ips:
                ips.append(ip)
        for ip in self.color_windows:
            if ip not in ips:
                ips.append(ip)
        for ip in ips:
            self.off_colors[ip] = {"r": int(r), "g": int(g), "b": int(b), "bri": int(bri)}
            dev = next((d for d in self.devices if d["ip"] == ip), None)
            mode = dev.get("mode", "stream") if dev else "stream"
            if mode == "off":
                self._push_off_color(ip)
            if ip == exclude_ip:
                continue  # the source window is already synced itself
            win = self.color_windows.get(ip)
            if win is not None:
                try:
                    win.set_color((int(r), int(g), int(b)), int(bri))
                    win.status_lbl.config(
                        text="Applied from another window",
                        fg=self.app.colors["text_dim"])
                except Exception:
                    pass
        print(f"[OK] Color rgb({r},{g},{b}) bri={bri} "
              f"applied to all {len(ips)} WLED modules")


    def close_all_wled_color_windows(self):
        """Close ALL open WLED module color picker windows."""
        for i, w in list(self.color_windows.items()):
            try:
                if w.winfo_exists():
                    w.destroy()
            except Exception:
                pass
        self.color_windows.clear()

    def open_wled_color_window(self, dev):
        """Open the individual color picker window for one WLED module.

        Only ONE color window can be open at a time:
        if another module's window is open — it is closed.
        """
        ip = dev["ip"]
        if not ip or not WLED_COLOR_WINDOW_AVAILABLE:
            return

        # Re-focus an already open window for this module (one window per module)
        existing = self.color_windows.get(ip)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return
            except Exception:
                pass
            self.color_windows.pop(ip, None)

        # Close any other module's color window — only one window stays open
        self.close_all_wled_color_windows()

        stored = self.off_colors.get(ip)
        if stored:
            init_rgb = (stored["r"], stored["g"], stored["b"])
            init_bri = stored["bri"]
        else:
            init_rgb = (10, 10, 10)
            init_bri = 255

        win = WLEDColorWindow(
            self.app.root,
            ip,
            initial_rgb=init_rgb,
            initial_bri=init_bri,
            default_rgb=init_rgb,  # the color selected in settings = "Default"
            colors=self.app.colors,
            on_color_change=lambda r, g, b, bri, ip=ip: self._on_wled_color_change(ip, r, g, b, bri),
            on_apply_all=lambda r, g, b, bri, ip=ip: self.apply_color_to_all_wled(r, g, b, bri, exclude_ip=ip)
        )

        def _on_close(i=ip, w=win):
            if self.color_windows.get(i) is w:
                del self.color_windows[i]
            try:
                w.destroy()
            except Exception:
                pass

        win.protocol("WM_DELETE_WINDOW", _on_close)
        self.color_windows[ip] = win

    def open_wled_web_ui(self, ip: str):
        """Open the WLED web interface of one module in the default browser."""
        import webbrowser
        ip = str(ip or "").strip()
        if not ip:
            return
        url = ip if ip.startswith("http") else f"http://{ip}"
        try:
            webbrowser.open(url)
            print(f"[INFO] Opening WLED web UI: {url}")
        except Exception as e:
            print(f"[ERROR] Failed to open WLED web UI {url}: {e}")

    # =========================
    # REMOVE DEVICE / UI LIST
    # =========================

    def remove_wled_device(self, index: int):
        """Remove WLED device"""
        if index < 0 or index >= len(self.devices):
            return

        dev = self.devices[index]
        ip = dev["ip"]

        try:
            restore_wled(dev["ip"])
        except:
            pass

        # Set the color selected in settings on the module before removal,
        # so the device keeps the user's chosen color (not the fixed 10,10,10)
        self._send_off_color_sync(ip)

        self.devices.pop(index)

        if ip in self.app.dev_modes:
            del self.app.dev_modes[ip]
        if self.sacn_available and ip in self.sacn_device_modes:
            del self.sacn_device_modes[ip]

        self.app.rebuild_master_mapping()

        # CRITICAL FIX: If E1.31 sACN protocol is active, update the sACN managers
        # to remove the device from sACN send loops.
        if self.app.current_protocol.get() == "E1.31":
            self.app._update_sacn_managers()
            print(f"[OK] E1.31 sACN managers updated after removing {ip}")

        self.app.mapping_fps.clear()
        self.app.mapping_counts.clear()

        self.update_wled_list()
        self._refresh_wled_combo_display()

        print("REMOVED:", ip)

    # =========================
    # MAPPING WINDOW
    # =========================

    def map_mapping_button(self):
        """Open mapping window from external maping.py file (single instance)."""
        app = self.app
        print("[INFO] Opening mapping window...")
        try:
            # Check if window is already open
            if app.mapping_window is not None:
                try:
                    # If window exists and still active - lift it up
                    if app.mapping_window.winfo_exists():
                        app.mapping_window.lift()
                        app.mapping_window.focus_force()
                        return
                    else:
                        # Window closed, reset reference
                        app.mapping_window = None
                except Exception:
                    app.mapping_window = None

            # Lazy import: maping.py is a heavy Tk module, main.py already
            # imports it at module level so this is resolved from sys.modules.
            from mapping.maping import open_mapping_window
            win = open_mapping_window(app.root)
            app.mapping_window = win
        except Exception as e:
            print(f"[ERROR] Failed to open mapping window: {e}")

    def update_wled_list(self):
        """Update WLED device list in UI"""
        # Qt shell mode (F2.1): the Tk device list was never built; the Qt
        # page renders devices from WLED_DEVICES directly (phase 3).
        if getattr(self.app, "wled_frame", None) is None:
            return
        # Preserve scroll position across the full rebuild below (destroying
        # all rows collapses the scrollregion and resets the canvas to top)
        try:
            scroll_pos = self.app.wled_canvas.yview()[0]
        except tk.TclError:
            scroll_pos = 0.0
        # Clear old widgets
        for widget in self.app.wled_frame.winfo_children():
            widget.destroy()

        colors = self.app.colors

        # Check device count - if more than 6, set fixed height and enable scrolling
        # Max height scales with screen resolution:
        #   1024px screen → 150px max, 2048px screen → 300px max
        device_count = len(self.devices)
        screen_height = self.app.root.winfo_screenheight()
        max_panel_height = int(screen_height * 150 / 1024)
        if max_panel_height < 100:
            max_panel_height = 100

        if device_count > 6:
            # Show max 6 rows with scrolling, capped at max_panel_height
            self.app.wled_canvas.configure(height=max_panel_height, yscrollincrement=55)
            self.app.wled_canvas.config(scrollregion=self.app.wled_canvas.bbox("all"))
        else:
            # Canvas takes space needed but not more than max_panel_height
            needed = device_count * 55 + 10 if device_count > 0 else 20
            self.app.wled_canvas.configure(height=min(needed, max_panel_height))

        for i, dev in enumerate(self.devices):
            row = tk.Frame(self.app.wled_frame, bg=colors["bg"])
            row.pack(fill="x", pady=(2, 0))

            name = dev["name"]
            led_info = f"{dev['length']} LEDs" if dev["mapping"] else "no mapping"
            # Reflect the per-module send mode in the status text
            _mode = dev.get("mode", "stream")
            _mode_names = {"stream": "LIVE", "pause": "PAUSE", "off": "OFF"}
            status = _mode_names.get(_mode, "LIVE") if dev["mapping"] else "Waiting"

            # Build device info text: IP (Name) [led_info] [status] [online_status]
            # Online status will be added later in ping thread or here
            main_text = f"{dev['ip']} ({name}) [{led_info}] [{status}]"

            # Status label with online indicator on the right side of IP info
            ip_label = tk.Label(
                row,
                text=main_text,
                font=("Consolas", 9),
                bg=colors["bg"],
                fg=colors["text_main"]
            )
            ip_label.pack(side="left", padx=(8, 12))

            # Real power consumption label for THIS module only
            # (per-crystal brightness after mapping, live-updated in update_gui_fps)
            _p0 = self.app.wled_dev_power.get(dev["ip"])
            power_label = tk.Label(
                row,
                text=f"{_p0['current_ma'] / 1000.0:.2f}A / {_p0['power_w']:.1f}W"
                if _p0 else "0.00A / 0.0W",
                font=("Consolas", 9),
                bg=colors["bg"],
                fg=colors["text_dim"]
            )
            power_label.pack(side="left", padx=(0, 12))
            if not hasattr(self.app, "wled_dev_power_labels"):
                self.app.wled_dev_power_labels = []
            else:
                self.app.wled_dev_power_labels = [
                    (ip, lbl) for ip, lbl in self.app.wled_dev_power_labels
                    if lbl.winfo_exists()
                ]
            self.app.wled_dev_power_labels.append((dev["ip"], power_label))

            # Online/Offline status label (right after IP info)
            online_status = dev["online"]
            if online_status:
                status_text = "Online"
                status_fg = colors["success"]  # Green
            else:
                status_text = "Offline"
                status_fg = colors["error"]  # Red

            status_label = tk.Label(
                row,
                text=f"[{status_text}]",
                font=("Consolas", 9),
                bg=colors["bg"],
                fg=status_fg
            )
            status_label.pack(side="left", padx=(4, 8))

            def create_button(parent, text, cmd):
                btn = tk.Button(
                    parent,
                    text=text,
                    font=("Segoe UI", 8),
                    bg=colors["panel_bg"],
                    fg=colors["text_main"],
                    bd=0,
                    command=lambda c=cmd: c(),
                    cursor="hand2",
                    relief="flat"
                )
                btn.pack(side="right", padx=(2, 6))
                return btn

            # Protocol selector — INDEPENDENT per device (DDP / E1.31)
            if self.sacn_available:
                device_proto = dev["protocol"]
                proto_btn_text = "⚡ DDP" if device_proto == "DDP" else "📡 E1.31"

                def _toggle_proto(d_ip=dev["ip"]):
                    for d in self.devices:
                        if d["ip"] == d_ip:
                            cur = d["protocol"]
                            d["protocol"] = "E1.31" if cur == "DDP" else "DDP"
                            print(f"[INFO] Device {d_ip} protocol: {cur} -> {d['protocol']}")
                            break
                    self.app.rebuild_master_mapping()
                    self.update_wled_list()

                proto_btn = tk.Button(
                    row,
                    text=proto_btn_text,
                    font=("Segoe UI", 8),
                    bg=colors["accent"],
                    fg="#1a1b26",
                    bd=0,
                    command=_toggle_proto,
                    cursor="hand2",
                    relief="flat"
                )
                proto_btn.pack(side="right", padx=(2, 6))

            create_button(row, "🧪 Test", lambda d=dev: self.test_wled_device(d["ip"], d["length"]))
            create_button(row, "🎨 Color", lambda d=dev: self.open_wled_color_window(d))
            create_button(row, "🌐 Browser", lambda d=dev: self.open_wled_web_ui(d["ip"]))
            create_button(row, "📂 Load Mapping", lambda i=i: self.app.load_mapping_for_device(i))
            create_button(row, "🗑 Delete", lambda i=i: self.remove_wled_device(i))

            # === Three-position mode button: LIVE / PAUSE / OFF ===
            # Packed right AFTER the "Stream 1/2" button (visually to its right).
            # Cycle on click: LIVE (stream) -> PAUSE (freeze last frame) -> OFF (no live)
            _dev_mode = dev.get("mode", "stream")
            _mode_btn_cfg = {
                "stream": ("▶ LIVE", colors["success"]),
                "pause":  ("⏸ PAUSE", colors["warning"]),
                "off":    ("⏻ OFF", colors["error"]),
            }
            mode_text, mode_fg = _mode_btn_cfg.get(_dev_mode, _mode_btn_cfg["stream"])
            mode_btn = tk.Button(
                row,
                text=mode_text,
                font=("Segoe UI", 8),
                bg=colors["panel_bg"],
                fg=mode_fg,
                bd=0,
                command=lambda d=dev: self.app.cycle_dev_mode(d),
                cursor="hand2",
                relief="flat"
            )
            mode_btn.pack(side="right", padx=(2, 6))

            def toggle_stream_cmd(dev=dev):
                idx = self.devices.index(dev)
                self.app.toggle_stream(idx)

            # Determine stream color based on whether the assigned stream is active
            dev_stream = dev['stream']
            if dev_stream == 1:
                stream_active = self.app.stream1_enabled
            else:
                stream_active = self.app.stream2_enabled

            btn_text = f"Stream {dev_stream}"
            stream_fg = colors["success"] if stream_active else colors["error"]

            stream_btn = tk.Button(
                row,
                text=btn_text,
                font=("Segoe UI", 8),
                bg=colors["panel_bg"],
                fg=stream_fg,
                bd=0,
                command=toggle_stream_cmd,
                cursor="hand2",
                relief="flat"
            )
            stream_btn.pack(side="right", padx=(2, 6))

        # Restore the scroll position captured before the rebuild (content
        # height is unchanged in the common case, so the fraction maps 1:1)
        try:
            self.app.wled_frame.update_idletasks()
            bbox = self.app.wled_canvas.bbox("all")
            if bbox:
                self.app.wled_canvas.config(scrollregion=bbox)
            self.app.wled_canvas.yview_moveto(scroll_pos)
        except tk.TclError:
            pass

    # =========================
    # CONNECT / PING THREAD
    # =========================

    def _connect_wled_device(self, dev: dict) -> bool:
        """
        Connect to WLED device and apply mapping if exists.
        Returns True on success, False otherwise.

        If device has mapping - switch to DDP mode (live: True).
        If no mapping - just connect without switching to DDP mode yet.
        """
        try:
            ip = dev["ip"]
            if not ip:
                return False

            # Check if device is online and set status
            is_online = self.ping_wled_device(ip)
            dev["online"] = is_online

            # Check if device has mapping
            mapping = dev.get("mapping")

            if mapping and len(mapping) > 0:
                # Device has mapping - switch to DDP mode (live: True)
                if is_online:
                    set_wled_ddp_mode(ip, keep_last_frame=True)
                else:
                    # Offline module: skip the HTTP call entirely instead of
                    # burning another 0.3s probe + failing (nothing to configure
                    # on a device we cannot reach)
                    print(f"[SKIP] WLED {ip} offline at load - DDP mode not set")
                dev["length"] = len(mapping)
                status_str = "Online" if is_online else "Offline"
                print(f"[OK] WLED {ip} connected ({status_str}) with {len(mapping)} LEDs from saved mapping (DDP mode ON)")
            else:
                # No mapping - just connect without DDP mode
                # Keep WLED in normal mode (live: False) until mapping is loaded
                dev["length"] = 0

                status_str = "Online" if is_online else "Offline"

                # Try to get LED count from device info for future use
                if is_online:
                    led_count = self.get_wled_led_count(ip)
                    print(f"[OK] WLED {ip} connected ({status_str}) (no mapping, ready for mapping)")
                else:
                    print(f"[OK] WLED {ip} connected ({status_str}) (no mapping)")

            return True

        except Exception as e:
            dev["online"] = False
            print(f"[ERROR] Failed to connect to WLED {dev['ip']}: {e}")
            return False

    def _wled_ping_loop(self):
        """
        Background thread that periodically pings WLED devices and updates their online status.
        Runs every 10 seconds for all devices to ensure accurate status.
        """
        while self.app.running and not self._ping_stop_event.is_set():
            try:
                # Ping ALL devices to check their current status
                for dev in self.devices:
                    ip = dev["ip"]
                    if ip:
                        is_online = self.ping_wled_device(ip)
                        dev["online"] = is_online

                # Power calculation must reflect the new online/offline state
                self.app._refresh_online_masks()

                # Update UI with new status (Tk mode only: in Qt mode nobody
                # pumps root.after, and the Qt page reads WLED_DEVICES live)
                if getattr(self.app, "preview_host", "tk") != "qt":
                    self.app.root.after(0, self.update_wled_list)

            except Exception as e:
                print(f"[ERROR] WLED ping loop error: {e}")

            # Wait 10 seconds before next check
            self._ping_stop_event.wait(timeout=10)

    def start_wled_ping_thread(self):
        """Start WLED device ping monitoring thread"""
        if not self._ping_thread_running:
            self._ping_thread_running = True
            self._ping_stop_event.clear()

            threading.Thread(
                target=self._wled_ping_loop,
                daemon=True
            ).start()
            print("[OK] WLED ping monitoring thread started (10s interval)")

