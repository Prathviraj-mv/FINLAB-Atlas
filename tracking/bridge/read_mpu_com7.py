"""Read the existing sketch's MPU6050 output and stream it to Fin Lab."""

import argparse
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import re
from pathlib import Path
import sys
from threading import Condition, Event, Lock, Thread
from time import monotonic
from urllib.parse import urlsplit

import serial


MAX_LINE_BYTES = 4096
VISION_INTERVAL = 0.02
VISION_LEASE = 0.5
VISION_SMOOTH_TIME = 0.10
VISION_MAX_SPEED = 90.0  # Degrees per second, per axis.
BRIDGE_VERSION = "camera-only-control-1"
PROJECT = Path(__file__).resolve().parents[1]
APP = PROJECT / "app"
SKETCH = PROJECT / "firmware" / "active_fin_control" / "active_fin_control.ino"
UI_ADDRESS = "127.0.0.1"
UI_PORT = 8765
ASSETS = {
    "/": ("index.html", "text/html"),
    "/index.html": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/balloon-view.js": ("balloon-view.js", "text/javascript"),
    "/balloon-tracking.js": ("balloon-tracking.js", "text/javascript"),
    "/cad-model.js": ("cad-model.js", "text/javascript"),
    "/scene.js": ("scene.js", "text/javascript"),
    "/telemetry.js": ("telemetry.js", "text/javascript"),
    "/styles.css": ("styles.css", "text/css"),
}


def serial_lines(port: serial.Serial, stop: Event) -> Iterator[str]:
    """Yield complete telemetry records and command replies from the one reader."""
    pending = bytearray()
    discard = False
    while not stop.is_set():
        fragment = port.read_until(size=MAX_LINE_BYTES)
        if not fragment:
            continue
        complete = fragment.endswith(b"\n")

        if len(pending) + len(fragment) > MAX_LINE_BYTES:
            pending.clear()
            discard = True
        if not discard:
            pending.extend(fragment)
        if not complete:
            continue

        if not discard:
            line = pending.decode("ascii", errors="replace").rstrip("\r\n")
            yield line
        pending.clear()
        discard = False


class VisionSmoother:
    """Ease camera targets into continuous angle commands without oscillation."""

    def __init__(self, dimensions: int = 2) -> None:
        self.dimensions = dimensions
        self.reset()

    def reset(self) -> None:
        self.position: tuple[float, ...] | None = None
        self.velocity = (0.0,) * self.dimensions
        self.time: float | None = None

    def update(self, target: tuple[float, ...], now: float) -> tuple[float, ...]:
        if self.position is None:
            self.position, self.time = target, now
            return target
        dt = min(0.1, max(0.0, now - self.time))
        self.time = now
        if dt == 0:
            return self.position
        omega = 2.0 / VISION_SMOOTH_TIME
        decay = math.exp(-omega * dt)
        position, velocity = [], []
        for value, speed, goal in zip(self.position, self.velocity, target):
            delta = value - goal
            motion = speed + omega * delta
            next_value = goal + (delta + motion * dt) * decay
            next_speed = (speed - omega * motion * dt) * decay
            limit = VISION_MAX_SPEED * dt
            bounded = max(value - limit, min(value + limit, next_value))
            if bounded != next_value:
                next_speed = (bounded - value) / dt
            position.append(bounded)
            velocity.append(next_speed)
        self.position = tuple(position)
        self.velocity = tuple(velocity)
        return self.position


class LiveFeed:
    def __init__(self, port: str) -> None:
        self.condition = Condition()
        self.serial_lock = Condition()
        self.command_lock = Lock()
        self.expected_reply: str | None = None
        self.reply: str | None = None
        self.vision_reply: str | None = None
        self.vision_reply_at = 0.0
        self.vision_command: str | None = None
        self.vision_until = 0.0
        self.vision_holding = False
        self.vision_target = (0.0, 0.0)
        self.vision_smoother = VisionSmoother()
        self.camera_only = False
        self.tracking_channels = (1, 2, 3, 4)
        self.tracking_angles: tuple[int, ...] | None = None
        self.servo_smoother = VisionSmoother(4)
        self.servo_telemetry: str | None = None
        self.port = port
        self.revision = 0
        self.event = ("waiting", "", monotonic())
        self.serial_port: serial.Serial | None = None

    def attach_serial(self, serial_port: serial.Serial) -> None:
        with self.serial_lock:
            self.serial_port = serial_port

    def detach_serial(self, serial_port: serial.Serial) -> None:
        with self.serial_lock:
            if self.serial_port is serial_port:
                self.serial_port = None
                self.vision_command = None
                self.vision_smoother.reset()
                self.camera_only = False
                self.tracking_angles = None
                self.serial_lock.notify_all()

    def accept_reply(self, line: str) -> None:
        with self.serial_lock:
            if line.startswith("VISION ") or line in {"ERR VISION", "ERR COMMAND"}:
                self.vision_reply = line
                self.vision_reply_at = monotonic()
            if self.expected_reply and (line == self.expected_reply or line.startswith("ERR ")):
                self.reply = line
                self.serial_lock.notify_all()

    def send_command(self, command: str) -> str:
        expected = command
        if command.startswith("SET "):
            expected = "SET CH" + command[4:]
        elif command == "CENTER":
            expected = "CENTERED"
        with self.command_lock, self.serial_lock:
            port = self.serial_port
            if port is None:
                raise serial.SerialException(f"{self.port} is not open")
            # IMU echoes (TILT/ANGLES) are telemetry, not output ownership.
            # Releasing vision for every echo repeatedly centered the servos.
            if command in {"MODE BENCH", "MODE LIVE", "CENTER"} or command.startswith("SET "):
                self._stop_vision_locked()
            self.expected_reply = expected
            self.reply = None
            try:
                port.write(f"{command}\n".encode("ascii"))
                self.serial_lock.wait_for(
                    lambda: self.reply is not None or self.serial_port is not port, timeout=2.0
                )
                if self.reply != expected:
                    raise serial.SerialException(self.reply or f"No board acknowledgement for {command}")
                return self.reply
            finally:
                self.expected_reply = None

    def claim_camera_control(self, channels: tuple[int, ...]) -> None:
        """Use the existing manual mode, preserving the last reported positions."""
        with self.serial_lock:
            if self.camera_only:
                self.tracking_channels = channels
                return
        with self.command_lock, self.serial_lock:
            self.tracking_channels = channels
            if self.camera_only:
                return
            port = self.serial_port
            if port is None:
                raise serial.SerialException(f"{self.port} is not open")
            fields = dict(re.findall(r"pin(3|9|5|6):\s*(\d+)", self.servo_telemetry or ""))
            if set(fields) != {"3", "9", "5", "6"}:
                raise serial.SerialException("Waiting for servo position telemetry before camera control")
            angles = tuple(int(fields[pin]) for pin in ("3", "9", "5", "6"))
            if not all(60 <= angle <= 120 for angle in angles):
                raise serial.SerialException("Servo telemetry is outside the supported 60–120 degree range")
            self.expected_reply, self.reply = "MODE BENCH", None
            try:
                # One handoff, then absolute SET commands. No VISION commands or
                # IMU angles participate in the camera control loop.
                packet = "MODE BENCH\n" + "".join(f"SET {i} {angle}\n" for i, angle in enumerate(angles, 1))
                port.write(packet.encode("ascii"))
                self.serial_lock.wait_for(lambda: self.reply is not None or self.serial_port is not port, timeout=2.0)
                if self.reply != "MODE BENCH":
                    raise serial.SerialException(self.reply or "No board acknowledgement for camera control")
                self.camera_only = True
                self.tracking_angles = angles
                self.servo_smoother.reset()
                self.servo_smoother.update(tuple(float(angle) for angle in angles), monotonic())
                self.vision_command = "VISION HOLD"
                self.vision_holding = True
                self.vision_smoother.reset()
            finally:
                self.expected_reply = None

    def send_command_nowait(self, command: str, *, camera_only: bool = False,
                            channels: tuple[int, ...] = (1, 2, 3, 4)) -> None:
        if command == "VISION START":
            self.claim_camera_control(channels)
            return
        if camera_only and command not in {"VISION HOLD", "VISION OFF"}:
            self.claim_camera_control(channels)
        # The acknowledgement waiter releases serial_lock, so tracking must not
        # acquire command_lock and wait up to two seconds behind a bench reply.
        with self.serial_lock:
            port = self.serial_port
            if port is None:
                raise serial.SerialException(f"{self.port} is not open")
            if command == "VISION OFF":
                self._stop_vision_locked(force=True)
            elif command == "VISION HOLD":
                self._hold_vision_locked()
            elif command.startswith("VISION "):
                _, pitch, roll = command.split()
                self.vision_target = (float(pitch), float(roll))
                self.vision_command = command
                self.vision_holding = False
                self.vision_until = monotonic() + VISION_LEASE
            else:
                port.write(f"{command}\n".encode("ascii"))

    def _stop_vision_locked(self, force: bool = False) -> None:
        was_active = self.vision_command is not None
        self.vision_command = None
        self.vision_until = 0.0
        self.vision_holding = False
        self.vision_smoother.reset()
        self.camera_only = False
        self.tracking_angles = None
        self.servo_smoother.reset()
        if self.serial_port is not None and (was_active or force):
            self.serial_port.write(b"VISION OFF\n")

    def _hold_vision_locked(self) -> None:
        """Freeze the last transmitted angles; HOLD is local, never a board command."""
        if self.vision_command is None or self.vision_holding:
            return
        if self.camera_only:
            self.servo_smoother.position = tuple(float(angle) for angle in self.tracking_angles)
            self.servo_smoother.velocity = (0.0,) * 4
            self.servo_smoother.time = monotonic()
            self.vision_holding = True
            self.vision_until = 0.0
            return
        position = self.vision_smoother.position
        if position is not None:
            self.vision_target = tuple(round(value, 3) for value in position)
        self.vision_smoother.position = self.vision_target
        self.vision_smoother.velocity = (0.0, 0.0)
        self.vision_smoother.time = monotonic()
        self.vision_holding = True
        self.vision_until = 0.0

    def write_vision(self) -> None:
        """Send the latest target at a steady rate, never a backlog of targets."""
        with self.serial_lock:
            if self.vision_command is None or self.serial_port is None:
                return
            now = monotonic()
            if not self.vision_holding and now >= self.vision_until:
                # A stalled browser must hold the last output, never center it.
                self._hold_vision_locked()
            if self.camera_only:
                if not self.vision_holding:
                    pitch, roll = self.vision_target
                    angles = [0] * 4
                    for channel, delta in zip(self.tracking_channels, (pitch, roll, -pitch, -roll)):
                        angles[channel - 1] = max(60, min(120, 90 + delta))
                    smoothed = self.servo_smoother.update(tuple(angles), now)
                    self.tracking_angles = tuple(round(angle) for angle in smoothed)
                packet = "".join(f"SET {i} {angle}\n" for i, angle in enumerate(self.tracking_angles, 1))
                self.serial_port.write(packet.encode("ascii"))
            else:
                pitch, roll = self.vision_smoother.update(self.vision_target, now)
                self.serial_port.write(f"VISION {pitch:.3f} {roll:.3f}\n".encode("ascii"))

    def publish(self, kind: str, text: str) -> None:
        with self.condition:
            self.revision += 1
            self.event = (kind, text, monotonic())
            self.condition.notify_all()

    def wait_after(self, previous: int) -> tuple[int, bytes | None]:
        with self.condition:
            changed = self.condition.wait_for(lambda: self.revision != previous, timeout=10)
            if not changed:
                return previous, None
            revision = self.revision
            kind, text, received = self.event
        payload = json.dumps({"port": self.port, "text": text, "ageMs": (monotonic() - received) * 1000})
        return revision, f"event: {kind}\ndata: {payload}\n\n".encode("utf-8")


def handler_for(feed: LiveFeed) -> type[BaseHTTPRequestHandler]:
    balloon = None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, _format: str, *_args: object) -> None:
            pass

        def do_GET(self) -> None:
            if self.headers.get("Host") not in {f"{UI_ADDRESS}:{UI_PORT}", f"localhost:{UI_PORT}"}:
                self.send_error(400, "Use the local Fin Lab address")
                return
            path = urlsplit(self.path).path
            if path == "/bench-info":
                self.reply_json(200, {"acknowledgements": True, "port": feed.port})
                return
            if path == "/vision-status":
                with feed.serial_lock:
                    reply = feed.vision_reply
                    age = (monotonic() - feed.vision_reply_at) * 1000 if reply else None
                    connected = feed.serial_port is not None
                    servo_telemetry = feed.servo_telemetry
                    vision_active = feed.vision_command is not None
                    vision_holding = vision_active and feed.vision_holding
                    control_source = "camera" if feed.camera_only else "live"
                self.reply_json(200, {"connected": connected, "reply": reply, "ageMs": age,
                                      "servoTelemetry": servo_telemetry,
                                      "bridgeVersion": BRIDGE_VERSION,
                                      "visionActive": vision_active, "visionHolding": vision_holding,
                                      "controlSource": control_source})
                return
            if path == "/imu":
                self.stream()
                return
            if path == "/" + SKETCH.relative_to(PROJECT).as_posix():
                file, content_type = SKETCH, "application/octet-stream"
            elif path in ASSETS:
                name, content_type = ASSETS[path]
                file = APP / name
            else:
                self.send_error(404)
                return
            try:
                body = file.read_bytes()
            except OSError:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", f"{content_type}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            if file == SKETCH:
                self.send_header("Content-Disposition", f'attachment; filename="{SKETCH.name}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            nonlocal balloon
            if self.headers.get("Host") not in {f"{UI_ADDRESS}:{UI_PORT}", f"localhost:{UI_PORT}"}:
                self.send_error(400, "Use the local Fin Lab address")
                return
            path = urlsplit(self.path).path
            if path == "/balloon-preview":
                try:
                    if balloon is None:
                        if str(PROJECT) not in sys.path:
                            sys.path.insert(0, str(PROJECT))
                        from bridge.balloon_preview import BalloonPreview
                        balloon = BalloonPreview(PROJECT / "X Balloon_tracking")
                    size = int(self.headers.get("Content-Length", "0"))
                    if self.headers.get_content_type() != "image/jpeg" or not 0 < size <= 500_000:
                        raise ValueError("Expected a JPEG camera frame")
                    result = balloon.frame(self.headers.get("X-Preview-Session", ""), self.rfile.read(size))
                except ValueError as error:
                    self.reply_json(400, {"error": str(error)})
                except ImportError:
                    self.reply_json(503, {"error": "Install the dependencies in X Balloon_tracking/requirements.txt."})
                else:
                    self.reply_json(200, result)
                return
            if path != "/servo":
                self.send_error(404)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if size < 1 or size > 512:
                    raise ValueError("Invalid request size")
                request = json.loads(self.rfile.read(size))
                command = command_from(request)
                if command.startswith("VISION"):
                    channels = tracking_channels_from(request)
                    feed.send_command_nowait(command, camera_only=request.get("action") == "vision",
                                             channels=channels)
                    reply = command
                else:
                    reply = feed.send_command(command)
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.reply_json(400, {"ok": False, "error": str(error)})
                return
            except serial.SerialException as error:
                self.reply_json(503, {"ok": False, "error": str(error)})
                return
            self.reply_json(200, {"ok": True, "reply": reply})

        def reply_json(self, status: int, value: dict[str, object]) -> None:
            body = json.dumps(value).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def stream(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            revision = -1
            try:
                while True:
                    revision, event = feed.wait_after(revision)
                    self.wfile.write(event or b": keepalive\n\n")
                    self.wfile.flush()
            except OSError:
                pass

    return Handler


def command_from(request: object) -> str:
    if not isinstance(request, dict):
        raise ValueError("Request must be an object")
    action = request.get("action")
    if action == "tracking_start":
        return "VISION START"
    if action in ("angles", "tilt"):
        second_axis = "yaw" if action == "angles" else "roll"
        values = [request.get("pitch"), request.get(second_axis)]
        if not all(type(v) in (int, float) and -360 <= v <= 360 and math.isfinite(v) for v in values):
            raise ValueError(f"Pitch and {second_axis} must be numbers between -360 and 360 degrees")
        return f"{action.upper()} {values[0]:.3f} {values[1]:.3f}"
    if action == "vision":
        values = [request.get("pitch"), request.get("roll")]
        if not all(type(v) in (int, float) and -360 <= v <= 360 and math.isfinite(v) for v in values):
            raise ValueError("Pitch and roll must be numbers between -360 and 360 degrees")
        return f"VISION {values[0]:.3f} {values[1]:.3f}"
    if action == "vision_off":
        # Older open tabs use this on camera/target loss. Preserve their output
        # too; only explicit MODE/CENTER/SET commands take control away.
        return "VISION HOLD"
    if action == "vision_hold":
        return "VISION HOLD"
    if action == "mode":
        mode = request.get("mode")
        if mode == "bench":
            return "MODE BENCH"
        if mode == "live":
            return "MODE LIVE"
        raise ValueError("Unknown mode")
    if action == "set":
        channel = request.get("channel")
        angle = request.get("angle")
        if not isinstance(channel, int) or channel not in range(1, 5):
            raise ValueError("Channel must be 1 through 4")
        if not isinstance(angle, int) or angle not in range(60, 121):
            raise ValueError("Angle must be 60 through 120")
        return f"SET {channel} {angle}"
    if action == "center":
        return "CENTER"
    raise ValueError("Unknown action")


def tracking_channels_from(request: dict) -> tuple[int, ...]:
    channels = request.get("channels", [1, 2, 3, 4])
    if not isinstance(channels, list) or len(channels) != 4 or any(type(v) is not int for v in channels) or set(channels) != {1, 2, 3, 4}:
        raise ValueError("Tracking requires four distinct servo channels from 1 to 4")
    return tuple(channels)


def open_serial(port_name: str) -> serial.Serial:
    """Open the device without toggling DTR/RTS after it is selected."""
    port = serial.Serial(baudrate=115200, timeout=0.25, write_timeout=0.5)
    port.dtr = False
    port.rts = False
    port.port = port_name
    port.open()
    return port


def forward_serial(feed: LiveFeed, stop: Event) -> None:
    """Read COM7 continuously, reopening it after USB/driver handle interruptions."""
    while not stop.is_set():
        port: serial.Serial | None = None
        try:
            feed.publish("waiting", f"Opening {feed.port}...")
            port = open_serial(feed.port)
            feed.attach_serial(port)
            print(f"Reading {feed.port} at 115200 baud.", file=sys.stderr)
            for line in serial_lines(port, stop):
                if line.startswith("Acc[g] ") and " | Gyro[deg/s] " in line:
                    with feed.serial_lock:
                        feed.servo_telemetry = line
                    sample = line.split(" | Servo[deg]", 1)[0]
                    feed.publish("mpu", sample)
                    print(sample, flush=True)
                else:
                    feed.accept_reply(line)
        except (serial.SerialException, OSError) as error:
            if not stop.is_set():
                feed.publish("serial-fault", str(error))
                print(f"COM7 interrupted: {error}. Retrying...", file=sys.stderr)
        finally:
            if port is not None:
                feed.detach_serial(port)
                try:
                    port.close()
                except serial.SerialException:
                    pass
        stop.wait(1.0)


def forward_vision(feed: LiveFeed, stop: Event) -> None:
    """Keep servo targets flowing independently of camera/HTTP frame timing."""
    deadline = monotonic()
    while not stop.is_set():
        try:
            feed.write_vision()
        except (serial.SerialException, OSError) as error:
            with feed.serial_lock:
                feed.vision_command = None
                feed.vision_smoother.reset()
            feed.publish("serial-fault", str(error))
        deadline += VISION_INTERVAL
        now = monotonic()
        if deadline < now:
            deadline = now + VISION_INTERVAL
        stop.wait(max(0.0, deadline - now))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM7", help="Serial port, default COM7.")
    args = parser.parse_args()

    feed = LiveFeed(args.port)
    try:
        with ThreadingHTTPServer((UI_ADDRESS, UI_PORT), handler_for(feed)) as server:
            stop = Event()
            reader = Thread(target=forward_serial, args=(feed, stop), daemon=True)
            writer = Thread(target=forward_vision, args=(feed, stop), daemon=True)
            reader.start()
            writer.start()
            print(f"Fin Lab is running. Open http://{UI_ADDRESS}:{UI_PORT}/", file=sys.stderr)
            try:
                server.serve_forever()
            finally:
                stop.set()
                writer.join(timeout=1.0)
                reader.join(timeout=1.0)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        print(f"Could not start Fin Lab at http://{UI_ADDRESS}:{UI_PORT}/. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
