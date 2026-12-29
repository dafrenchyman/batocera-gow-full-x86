"""Model stock executable/kernel/display boundaries with real owned processes.

The production native Probe, shared receiver scenario, controller socket client,
file ownership and PNG publisher are not replaced. This is not native acceptance.
"""

import base64
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from collections.abc import Mapping
from pathlib import Path
from types import FrameType

from batocera_gow.runtime.diagnostics.input.receiver import (
    evidence as receiver_evidence,
)
from batocera_gow.runtime.diagnostics.input.receiver import (
    x11_receiver as receiver_x11_receiver,
)
from batocera_gow.runtime.input.process_pins import process_stat
from batocera_gow.runtime.input.shortcut.protocol import packet, send_packet


class Display(receiver_x11_receiver.Receiver):
    """Supply external observations to real Receiver.collect/until and case rules."""

    def __init__(self) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Initialize only external display state, not a fake native connection."""
        self.pending: list[receiver_evidence.Event] = []
        self.names_held: list[str] = []
        self.unknown = 0
        self.origin = time.monotonic()
        self.closed = False
        self.lock = threading.Lock()

    def read(self) -> list[receiver_evidence.Event]:
        """Drain one independently observed display queue."""
        with self.lock:
            result, self.pending = self.pending, []
        return result

    def held(self) -> list[str]:
        """Query held display state independently from receiver event counting."""
        with self.lock:
            return sorted(self.names_held)

    def focused(self) -> bool:
        """The external display fixture keeps only its owned receiver focused."""
        return not self.closed

    def reset_pointer(self) -> None:
        """Clear observations before the shared held-chord body starts."""
        self.read()

    def emit(self, names: list[str], *, pressed: bool) -> None:
        """Publish literal X11 observations and a separate keymap state."""
        with self.lock:
            for name in names:
                self.pending.append(
                    {
                        "kind": "key",
                        "key": name,
                        "action": "press" if pressed else "release",
                        "at_us": round((time.monotonic() - self.origin) * 1_000_000),
                        "server_time_ms": int(time.monotonic() * 1000) & 0xFFFFFFFF,
                    }
                )
            self.names_held = list(names) if pressed else []

    def close(self) -> None:
        """Retain an observable display cleanup receipt."""
        self.closed = True


class Platform:
    """Own a root wire model, independent final and fresh generation children."""

    def __init__(self, root: Path) -> None:
        """Allocate owned model files and start the independently retained final."""
        self.root = root
        self.configuration = root / "evmapy"
        self.configuration.mkdir()
        self.context_path = root / "hotkeygen.state"
        self.context_path.write_bytes(
            b'{"context":{"name":"es","keys":{"menu":"KEY_SPACE"}},"include_common":false}'
        )
        self.context_path.chmod(0o600)
        self.original_context = self.context_path.read_bytes()
        self.display = Display()
        self.endpoint = root / "s"
        self.listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.listener.bind(str(self.endpoint))
        self.listener.listen(4)
        self.listener.settimeout(0.05)
        self.stopping = threading.Event()
        self.errors: list[Exception] = []
        self.requests: list[dict[str, object]] = []
        self.responses: list[dict[str, object]] = []
        self.frames: list[list[tuple[int, int, int]]] = []
        self.frame: list[tuple[int, int, int]] = []
        self.pad = False
        self.pad_number = 50
        self.pad_child: subprocess.Popen[bytes] | None = None
        self.pad_exits: list[int] = []
        self.generation = 0
        self.child: subprocess.Popen[bytes] | None = None
        self.last_stop: dict[str, object] | None = None
        self.stops: list[dict[str, object]] = []
        self.records: list[dict[str, object]] = []
        self.source_paths: list[Path] = []
        self.original_read = Path.read_bytes
        self.process_factory = subprocess.Popen
        self.final = self.launch("final")
        self.final_start = process_stat(self.final.pid)[1]
        self.final_source: dict[str, object] = {
            "name": "batocera hotkeys",
            "role": "final",
            "node": "/dev/input/event40",
            "sysname": "input40",
            "source_pid": self.final.pid,
        }
        self.status_path = root / "status.json"
        self.status_path.write_text(
            json.dumps(
                {
                    "ready": True,
                    "display_backend": "stock-labwc",
                    "route": "stock-final-keyboard-to-LabWC-libinput",
                    "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
                    "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
                    "sources": [self.final_source],
                    "compositor_pid": os.getpid(),
                    "compositor_start": process_stat(os.getpid())[1],
                    "input_fds": [17],
                }
            ),
            encoding="utf-8",
        )
        self.thread = threading.Thread(target=self.serve)
        self.thread.start()

    def launch(self, name: str) -> subprocess.Popen[bytes]:
        """Require actual readiness after the child installs its TERM handler."""
        ready = self.root / (name + "-ready")
        process = self.process_factory(
            [sys.executable, __file__, "daemon", str(ready)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 3
        while not ready.exists():
            if process.poll() is not None or time.monotonic() >= deadline:
                process.kill()
                process.wait(timeout=3)
                message = "Fixture stock daemon failed readiness"
                raise RuntimeError(message)
            time.sleep(0.005)
        return process

    def context_file(self) -> dict[str, object] | None:
        """Observe actual bytes and metadata at the root-service wire boundary."""
        if not self.context_path.exists():
            return None
        content = self.original_read(self.context_path)
        info = self.context_path.stat()
        return {
            "path": "/var/run/hotkeygen.state",
            "identity": [info.st_dev, info.st_ino],
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": 0o600,
            "nlink": 1,
            "size": len(content),
            "bytes_base64": base64.b64encode(content).decode("ascii"),
            "value": json.loads(content),
        }

    def saved_context(self) -> dict[str, object]:
        """Read stock helper's written envelope, not the app request arguments."""
        envelope = receiver_evidence.object_record(
            json.loads(self.original_read(self.context_path))
            if self.context_path.exists()
            else {
                "context": json.loads(os.environ["TRANSPORT_DEFAULT_CONTEXT"]),
                "include_common": True,
            }
        )
        return receiver_evidence.object_record(envelope["context"])

    def state(self) -> dict[str, object]:
        """Return live child and actual prepared-file identities on the root wire."""
        context = self.saved_context()
        names = {
            "KEY_SPACE": 57,
            "KEY_LEFTCTRL": 29,
            "KEY_F12": 88,
            "KEY_F9": 67,
            "KEY_F10": 68,
        }
        numeric: dict[str, object] = {}
        mappings = dict(receiver_evidence.object_record(context["keys"]))
        envelope = (
            json.loads(self.original_read(self.context_path))
            if self.context_path.exists()
            else {"include_common": True}
        )
        if envelope.get("include_common", True):
            mappings = {
                **json.loads(os.environ.get("TRANSPORT_COMMON_CONTEXT", "{}")),
                **mappings,
            }
        for key, value in mappings.items():
            numeric[key] = (
                [names[str(name)] for name in value]
                if isinstance(value, list)
                else names.get(str(value), value)
            )
        shortcut: dict[str, object] | None = None
        if self.child is not None:
            shortcut = {
                "phase": "running",
                "output": "usable",
                "configuration": self.records,
                "source": {
                    "name": "evmapy",
                    "role": "shortcut",
                    "source_pid": self.child.pid,
                    "sysname": "input" + str(100 + self.generation),
                    "node": "/dev/input/event" + str(100 + self.generation),
                },
            }
        return {
            "context_file": self.context_file(),
            "context": {"name": context["name"], "keys": numeric},
            "shortcut": shortcut,
            "last_stop": self.last_stop,
        }

    def start(self) -> None:
        """Pin the actual config bytes before starting a fresh independent child."""
        if self.child is not None:
            message = "Fixture refuses an already active generation"
            raise RuntimeError(message)
        self.records = []
        for path in self.configuration.glob("*.json"):
            info = path.stat()
            content = self.original_read(path)
            self.records.append(
                {
                    "name": path.name,
                    "device": info.st_dev,
                    "inode": info.st_ino,
                    "content": content.decode("utf-8"),
                    "size": len(content),
                }
            )
        if len(self.records) != 1:
            message = "Fixture requires the actual exclusive prepared config"
            raise RuntimeError(message)
        self.generation += 1
        self.source_paths = [
            self.root / ("generation-" + str(self.generation) + "-" + part)
            for part in ("node", "sysfs", "metadata", "publication")
        ]
        for path in self.source_paths:
            path.write_bytes(b"owned")
        self.child = self.launch("shortcut")

    def stop(self) -> None:
        """Observe SIGTERM/zero reaping before modeling kernel publication removal."""
        child = self.child
        if child is None:
            return
        start = process_stat(child.pid)[1]
        child.terminate()
        code = child.wait(timeout=3)
        self.child = None
        held = self.display.held()
        if held:
            self.display.emit(held, pressed=False)
        for path in self.source_paths:
            path.unlink()
        self.last_stop = {
            "pid": child.pid,
            "start": start,
            "returncode": code,
            "forced_kill": False,
            "cleanup": {
                "node_absent": not self.source_paths[0].exists(),
                "sysfs_absent": not self.source_paths[1].exists(),
                "metadata_absent": not self.source_paths[2].exists(),
                "publication_absent": not self.source_paths[3].exists(),
                "socket_absent": not (self.root / "shortcut-ready").exists(),
                "final_neutral": not self.display.held(),
            },
        }
        self.stops.append(self.last_stop)

    def clear(self) -> None:
        """Remove only the stopped generation's unchanged prepared config."""
        if self.child is not None:
            message = "Cannot clear active fixture generation"
            raise RuntimeError(message)
        for record in self.records:
            path = self.configuration / str(record["name"])
            info = path.stat()
            if (
                info.st_dev != record["device"]
                or info.st_ino != record["inode"]
                or self.original_read(path) != str(record["content"]).encode("utf-8")
            ):
                message = "Fixture preserves replaced prepared config"
                raise RuntimeError(message)
            path.unlink()
        self.records = []

    def dispatch(self, value: Mapping[str, object]) -> dict[str, object]:
        """Accept the production fixed client vocabulary, never a target selector."""
        command = value["command"]
        if command == "stock-state":
            return self.state()
        if command == "start":
            self.start()
            return {"operation": "start"}
        if command == "stop":
            self.stop()
            return {"operation": "stop", "last_stop": self.last_stop}
        if command == "clear":
            self.clear()
            return {"operation": "clear"}
        if command != "suite-pad":
            message = "Unexpected native fixture command"
            raise RuntimeError(message)
        return self.pad_operation(value)

    def pad_operation(self, value: Mapping[str, object]) -> dict[str, object]:
        """Keep the fixed suite-pad extension separate from stock operations."""
        operation = value["operation"]
        if operation == "create":
            if self.pad:
                message = "Cannot replace fixture pad"
                raise RuntimeError(message)
            self.pad = True
            self.pad_child = self.launch("pad")
            self.pad_number += 1
            return {
                "source": {
                    "name": "GoW native regression gamepad",
                    "role": "shortcut",
                    "node": "/dev/input/event" + str(self.pad_number),
                    "sysname": "input" + str(self.pad_number),
                    "source_pid": self.pad_child.pid,
                }
            }
        if not self.pad:
            message = "Fixture pad absent"
            raise RuntimeError(message)
        if operation == "close":
            self.close_pad()
            return {"phase": "stopped"}
        if operation == "edge":
            self.frame.append(
                (
                    int(str(value["type"])),
                    int(str(value["code"])),
                    int(str(value["value"])),
                )
            )
        elif operation == "syn":
            self.frames.append(self.frame)
            frame, self.frame = self.frame, []
            self.translate_frame(frame)
        else:
            message = "Unexpected fixed pad operation"
            raise RuntimeError(message)
        return {"phase": "running"}

    def translate_frame(self, frame: list[tuple[int, int, int]]) -> None:
        """Model stock translation only while its independent child is active."""
        if self.child is not None and frame:
            pressed = frame[-1][2] == 1
            button = frame[-1][1] if pressed else frame[0][1]
            if button == 315:
                names = ["Control_L", "F12"]
            elif button == 307:
                marker = receiver_evidence.object_record(self.saved_context()["keys"])[
                    "save_state"
                ]
                names = ["F9" if marker == "KEY_F9" else "F10"]
            else:
                message = "Unexpected controller event in loss fixture"
                raise RuntimeError(message)
            if pressed or self.display.held():
                self.display.emit(names, pressed=pressed)

    def serve(self) -> None:
        """Exchange real bounded SEQPACKET messages and preserve model failures."""
        while not self.stopping.is_set():
            try:
                channel, _address = self.listener.accept()
            except TimeoutError:
                continue
            try:
                with channel:
                    value = packet(channel)
                    self.requests.append(value)
                    result = self.dispatch(value)
                    if value["command"] in ("start", "stop", "clear"):
                        response = {
                            **result,
                            "ok": True,
                            "generation": self.generation,
                            "last_stop": self.last_stop,
                            "output": "usable"
                            if self.child is not None
                            else "inactive",
                        }
                    else:
                        response = {**result, "ok": True, "command": value["command"]}
                    self.responses.append(response)
                    send_packet(channel, response)
            except Exception as error:  # noqa: BLE001 - retain every server-thread failure for the owning test
                self.errors.append(error)
                break

    def close_pad(self) -> None:
        """Withdraw the root model's real fixed producer, not an app child."""
        child, self.pad_child = self.pad_child, None
        self.pad = False
        if child is not None:
            if child.poll() is None:
                child.terminate()
            self.pad_exits.append(child.wait(timeout=3))

    def close(self) -> None:
        """Release both real children independently even when the assertion fails."""
        self.stopping.set()
        self.thread.join(timeout=3)
        self.listener.close()
        try:
            self.stop()
        finally:
            try:
                self.close_pad()
            finally:
                if self.final.poll() is None:
                    self.final.terminate()
                self.final.wait(timeout=3)


def png() -> bytes:
    """Produce real PNG bytes with the independent display fixture's fixed mode."""

    def chunk(name: bytes, value: bytes) -> bytes:
        return (
            struct.pack("!I", len(value))
            + name
            + value
            + struct.pack("!I", zlib.crc32(name + value))
        )

    pixels = (b"\x00" + bytes([40, 120, 200]) * 320) * 240
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack("!IIBBBBB", 320, 240, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(pixels))
        + chunk(b"IEND", b"")
    )


def main() -> int:
    """Provide actual finite stock-command/process boundaries for the test."""
    mode = sys.argv[1]
    if mode == "daemon":
        ready = Path(sys.argv[2])
        running = True

        def stop(_number: int, _frame: FrameType | None) -> None:
            nonlocal running
            running = False

        signal.signal(signal.SIGTERM, stop)
        ready.write_bytes(b"ready")
        try:
            while running:
                time.sleep(0.01)
        finally:
            ready.unlink()
    elif mode == "hotkeygen":
        arguments = sys.argv[2:]
        if arguments == ["--default-context"]:
            Path(os.environ["TRANSPORT_CONTEXT_PATH"]).unlink(missing_ok=True)
            return 0
        include_common = "--disable-common" not in arguments
        arguments = [value for value in arguments if value != "--disable-common"]
        if len(arguments) != 3 or arguments[0] != "--new-context":
            return 2
        path = Path(os.environ["TRANSPORT_CONTEXT_PATH"])
        path.write_text(
            json.dumps(
                {
                    "context": {"name": arguments[1], "keys": json.loads(arguments[2])},
                    "include_common": include_common,
                }
            ),
            encoding="utf-8",
        )
    elif mode == "hotkeygen-failure":
        sys.stdout.write("\u03a9" * 1536 + "OUT\n")
        sys.stderr.write("E" * 1100 + "ERR\n")
        return 17
    elif mode == "wlr-randr":
        sys.stdout.write(
            json.dumps(
                [
                    {
                        "name": "WL-1",
                        "enabled": True,
                        "modes": [
                            {
                                "width": 320,
                                "height": 240,
                                "current": True,
                                "refresh": 60000,
                            }
                        ],
                    }
                ]
            )
            + "\n"
        )
    elif mode == "grim":
        sys.stdout.buffer.write(png())
    else:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
