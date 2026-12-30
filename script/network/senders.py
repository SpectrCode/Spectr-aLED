"""
Stream senders (Wave 1 refactoring, extracted from main.py)
============================================================
Owns the per-stream send loops that consume mapped frames from the app's
DDP queues and push them to every WLED device using the device's configured
protocol (DDP or E1.31 sACN), plus the sACN frame builder call.

`send_ddp` is injected by the app (ddp_controller.py owns the global DDP
socket), which avoids a circular import main -> senders -> main.
"""

import time
from queue import Empty

# E1.31 sACN support (mirrors main.py's conditional import)
try:
    from network.e131_controller import (
        CHANNELS_PER_UNIVERSE,
        LEDS_PER_UNIVERSE,
        SACN_PORT,
        START_UNIVERSE,
        build_sacn_packet,
        get_sacn_socket,
    )
    HAS_SACN = True
except ImportError:
    HAS_SACN = False


# Per-stream attribute names on the app object
_STREAM_ATTRS = {
    1: dict(
        enabled="stream1_enabled",
        queue="ddp_queue",
        last="last_ddp_frame",
        streaming="streaming_enabled",
        slices="device_slices",
        delay="ddp_delay_ms",
        frames="ddp_frame_count",
        sacn="sacn1_frame_count",
        last_time="last_ddp_frame_time",
    ),
    2: dict(
        enabled="stream2_enabled",
        queue="ddp2_queue",
        last="last_ddp2_frame",
        streaming="streaming2_enabled",
        slices="device_slices2",
        delay="ddp2_delay_ms",
        frames="ddp2_frame_count",
        sacn="sacn2_frame_count",
        last_time="last_ddp2_frame_time",
    ),
}


class StreamSender:
    """Send loop for one stream (1 or 2). One instance per stream."""

    def __init__(self, app, stream: int, ddp_send):
        """
        Args:
            app: GPUCaptureApp instance (owns queues / device state)
            stream: 1 or 2
            ddp_send: callable(ip, data) used to send DDP packets
                      (main.send_ddp, injected to avoid circular import)
        """
        if stream not in _STREAM_ATTRS:
            raise ValueError("stream must be 1 or 2")
        self.app = app
        self.stream = stream
        self.a = _STREAM_ATTRS[stream]
        self.ddp_send = ddp_send

    # ------------------------------------------------------------------
    # sACN
    # ------------------------------------------------------------------
    def send_sacn_frame(self, ip: str, rgb_data: bytes, led_count: int, seq_counters: dict):
        """Send frame via E1.31 sACN protocol

        Args:
            ip: Device IP
            rgb_data: RGB data bytes
            led_count: Number of LEDs
            seq_counters: Dictionary of sequence counters per device
        """
        if not HAS_SACN:
            return

        sock = get_sacn_socket()
        if not sock:
            return

        universe_count = (led_count + LEDS_PER_UNIVERSE - 1) // LEDS_PER_UNIVERSE
        seq = seq_counters.get(ip, 0)
        destination = (ip, SACN_PORT)

        try:
            for uni_index in range(universe_count):
                led_start = uni_index * LEDS_PER_UNIVERSE
                if led_start >= led_count:
                    break

                channel_start = uni_index * CHANNELS_PER_UNIVERSE
                channel_end = min(channel_start + CHANNELS_PER_UNIVERSE, len(rgb_data))
                if channel_start >= len(rgb_data):
                    break

                universe_data = rgb_data[channel_start:channel_end]
                universe_num = START_UNIVERSE + uni_index

                packet = build_sacn_packet(
                    universe=universe_num,
                    data=universe_data,
                    sequence=seq
                )
                sock.sendto(packet, destination)

            seq_counters[ip] = (seq + 1) & 0xFF
        except Exception as e:
            print(f"[ERROR] sACN send failed for {ip}: {e}")

    # ------------------------------------------------------------------
    # Send loop (identical shape for both streams; state via self.a)
    # ------------------------------------------------------------------
    def run(self):
        """Unified send loop for this stream - supports DDP and E1.31 sACN per device.

        Each device can independently use DDP or E1.31 sACN protocol.
        The loop consumes frames from the queue and routes them to each device
        using its configured protocol.
        """
        app = self.app
        a = self.a
        get = lambda name: getattr(app, name)  # noqa: E731

        # sACN sequence counters per device
        sacn_seq_counters = {}

        while get("running"):
            if not get(a["enabled"]):
                time.sleep(0.01)
                continue

            try:
                frame = get(a["queue"]).get(timeout=0.5)
            except Empty:
                # Keepalive - resend last frame to all devices
                if (
                    get(a["last"]) is not None
                    and get(a["streaming"])
                    and get(a["enabled"])
                ):
                    frame_view = memoryview(get(a["last"]))

                    for dev in get(a["slices"]):
                        # Skip paused / off modules - they freeze on the last frame
                        if app.dev_modes.get(dev["ip"], "stream") != "stream":
                            continue
                        start = dev["start"] * 3
                        end = dev["end"] * 3
                        chunk = bytes(frame_view[start:end])

                        protocol = dev["protocol"]
                        led_count = dev["end"] - dev["start"]

                        if protocol == "DDP":
                            self.ddp_send(dev["ip"], chunk)
                        elif protocol == "E1.31":
                            self.send_sacn_frame(dev["ip"], chunk, led_count, sacn_seq_counters)

                    continue

                time.sleep(0.01)
                continue

            if not get(a["streaming"]) or not get(a["enabled"]):
                continue

            frame_view = memoryview(frame)

            ddp_sent = False
            sacn_sent = False

            # Only modules in "stream" (LIVE) mode receive new frames
            ddp_devices = [dev for dev in get(a["slices"])
                           if dev["protocol"] == "DDP"
                           and app.dev_modes.get(dev["ip"], "stream") == "stream"]
            sacn_devices = [dev for dev in get(a["slices"])
                            if dev["protocol"] == "E1.31"
                            and app.dev_modes.get(dev["ip"], "stream") == "stream"]

            # Send DDP frames
            ddp_send_start = time.perf_counter()
            for dev in ddp_devices:
                start = dev["start"] * 3
                end = dev["end"] * 3
                chunk = bytes(frame_view[start:end])
                self.ddp_send(dev["ip"], chunk)
                ddp_sent = True
            if ddp_devices:
                setattr(app, a["delay"], (time.perf_counter() - ddp_send_start) * 1000)

            # Send sACN frames
            sacn_send_start = time.perf_counter()
            for dev in sacn_devices:
                start = dev["start"] * 3
                end = dev["end"] * 3
                chunk = bytes(frame_view[start:end])
                led_count = dev["end"] - dev["start"]
                self.send_sacn_frame(dev["ip"], chunk, led_count, sacn_seq_counters)
                sacn_sent = True
            if sacn_devices:
                setattr(app, a["delay"], (time.perf_counter() - sacn_send_start) * 1000)

            setattr(app, a["last"], frame)

            if ddp_sent:
                setattr(app, a["frames"], get(a["frames"]) + 1)
            if sacn_sent:
                setattr(app, a["sacn"], get(a["sacn"]) + 1)
            setattr(app, a["last_time"], time.perf_counter())
