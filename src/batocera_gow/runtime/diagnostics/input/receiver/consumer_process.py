"""Owned SDL child, snapshot channel and original stderr settlement."""

import os
import re
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.frontend.identity import confined_process
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.shortcut.protocol import packet, send_packet
from batocera_gow.runtime.resources import publish_bytes
from batocera_gow.runtime.selection import ImageSelection

from .control import integer
from .evidence import object_record, object_rows, require


class ConsumerProcess:
    """Own a real installed SDL child and a read-only fresh snapshot channel."""

    def __init__(
        self,
        backend: str,
        *,
        mode: ProducerMode,
        selection: ImageSelection,
        role: str | None = None,
    ) -> None:
        """Pin backend separately from the two independently owned legacy roles."""
        require(
            role is None or (backend == "x11" and role in ("foreground", "cover")),
            "Invalid SDL consumer role/backend",
        )
        self.backend, self.role = backend, role
        self.mode = mode
        self.selection = selection
        selected_output = os.environ.get("GOW_NATIVE_RESULTS")
        self.output_directory = (
            Path(selected_output)
            if selected_output == "/home/retro/.native-evidence"
            else None
        )
        self.frames_submitted = 0
        self.channel, child_channel = socket.socketpair(
            socket.AF_UNIX, socket.SOCK_SEQPACKET
        )
        self.channel.settimeout(5)
        self.pin: OwnedProcess | None = None
        self.process: subprocess.Popen[bytes] | None = None
        self.stderr: PrivateOutput | None = None
        self.display = os.environ.get("DISPLAY")
        self.offset = 0
        self.window: int | None = None
        self.latest: dict[str, object] | None = None
        self.pending_snapshot_ns: int | None = None
        environment = dict(os.environ, SDL_VIDEODRIVER=backend, SDL_AUDIODRIVER="dummy")
        try:
            self.process = subprocess.Popen(  # noqa: S603 - fixed installed module; inherited read-only channel
                [
                    sys.executable,
                    "-m",
                    "batocera_gow.runtime.diagnostics.input.receiver.sdl_consumer",
                    "--backend",
                    backend,
                    "--channel",
                    str(child_channel.fileno()),
                    *(["--role", role] if role is not None else []),
                ],
                env=environment,
                cwd=resources.RUNTIME_ROOT,
                pass_fds=(child_channel.fileno(),),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            self.launched_ns = time.monotonic_ns()
            if self.process.stderr is not None:
                self.stderr = PrivateOutput(self.process.stderr)
            self.pin = OwnedProcess(self.process.pid)
        except BaseException:
            self.close()
            raise
        finally:
            child_channel.close()

    def _snapshot_packet(
        self, *, timeout: float, deadline_ns: int | None
    ) -> tuple[int, dict[str, object]]:
        """Bound both halves of the existing IPC exchange without resending."""
        require(
            0 < timeout <= MAX_SNAPSHOT_SECONDS, "SDL observation deadline is unbounded"
        )

        def bound_channel() -> None:
            remaining = (
                timeout
                if deadline_ns is None
                else min(timeout, (deadline_ns - time.monotonic_ns()) / 1_000_000_000)
            )
            require(remaining > 0, "SDL snapshot original absolute deadline expired")
            self.channel.settimeout(remaining)

        bound_channel()
        if self.pending_snapshot_ns is None:
            sent = time.monotonic_ns()
            send_packet(self.channel, {"command": "snapshot"})
            self.pending_snapshot_ns = sent
        sent = self.pending_snapshot_ns
        if deadline_ns is not None:
            bound_channel()
        state = packet(self.channel)
        self.pending_snapshot_ns = None
        return sent, state

    def snapshot(
        self, *, timeout: float = 1, deadline_ns: int | None = None
    ) -> dict[str, object]:
        """Require a fresh pinned reply within an optional shared absolute budget."""
        pin, process = self.pin, self.process
        require(
            pin is not None
            and process is not None
            and pin.valid()
            and process.poll() is None,
            "Owned SDL consumer died before observation",
        )
        if pin is None:
            message = "SDL consumer pin missing"
            raise ProcessLookupError(message)
        sent, state = self._snapshot_packet(timeout=timeout, deadline_ns=deadline_ns)
        self.latest = state
        require(
            state.get("status") == "ready"
            and state.get("pid") == pin.pid
            and state.get("start") == pin.start
            and state.get("backend_actual") == self.backend
            and integer(state.get("sampled_ns")) >= sent,
            "SDL snapshot is failed, stale or belongs to another process/backend",
        )
        if self.role is not None:
            require(
                state.get("role") == self.role
                and state.get("producer_source") == "gamescope-environment"
                and state.get("display") == os.environ.get("DISPLAY"),
                "Legacy SDL role or actual producer/display differs",
            )
        require(
            state.get("credentials")
            == {
                "uid": list(os.getresuid()),
                "gid": list(os.getresgid()),
                "groups": sorted(os.getgroups()),
            },
            "SDL consumer changed the configured application identity/groups",
        )
        state["process"] = confined_process(
            pid=pin.pid,
            uid=os.getuid(),
            gid=os.getgid(),
            ancestor=os.getpid(),
            selection=self.selection,
        )
        state["identity"] = process_receipt(pin)
        window = integer(state.get("window_id"))
        require(
            window > 0 and (self.window is None or self.window == window),
            "SDL diagnostic window identity changed",
        )
        producer = object_record(state.get("producer"))
        geometry = [self.mode.width, self.mode.height]
        require(
            producer == asdict(self.mode)
            and all(type(value) is int for value in producer.values()),
            "SDL producer differs from configured immutable mode",
        )
        for field in ("window_dimensions", "drawable_dimensions"):
            dimensions = state.get(field)
            require(
                isinstance(dimensions, list)
                and all(type(value) is int for value in dimensions)
                and dimensions == geometry,
                "SDL window/drawable differs from configured immutable geometry",
            )
        color = (
            [26, 179, 51, 255]
            if (self.role or self.backend) in ("wayland", "foreground")
            else [179, 26, 153, 255]
        )
        readback = state.get("readback_rgba")
        observed_color = state.get("color_rgba")
        require(
            isinstance(observed_color, list)
            and observed_color == color
            and all(type(value) is int for value in observed_color)
            and isinstance(readback, list)
            and len(readback) == RGBA_CHANNELS
            and all(
                type(value) is int and 0 <= value <= COLOR_CHANNEL_MAX
                for value in readback
            )
            and all(
                abs(readback[index] - color[index]) <= PIXEL_TOLERANCE
                for index in range(3)
            )
            and type(state.get("readback_gl_error")) is int
            and state["readback_gl_error"] == 0,
            "SDL original center-pixel/readback proof failed",
        )
        frames = state.get("frames_submitted")
        require(
            type(frames) is int and int(str(frames)) >= max(1, self.frames_submitted),
            "SDL actual completed frame count is missing or regressed",
        )
        gl = object_record(state.get("gl"))
        require(
            all(
                isinstance(gl.get(field), str) and gl[field]
                for field in ("vendor", "renderer", "version")
            )
            and not any(
                term in str(gl["renderer"]).lower()
                for term in (
                    "llvmpipe",
                    "softpipe",
                    "swrast",
                    "software rasterizer",
                    "swiftshader",
                )
            ),
            "SDL hardware GL renderer proof missing",
        )
        self.frames_submitted = int(str(frames))
        self.window = window
        require(
            type(state.get("focused")) is bool
            and type(state.get("space_held")) is bool,
            "SDL focus/held observation absent",
        )
        events = object_rows(state.get("events"))
        require(
            len(events) <= MAX_SDL_EVENTS and self.offset <= len(events),
            "SDL event transcript truncated",
        )
        for index, event in enumerate(events):
            require(
                event.get("index") == index
                and event.get("kind") == "key"
                and event.get("key") == "SPACE"
                and event.get("window_id") == window
                and event.get("action") in ("press", "release")
                and type(event.get("repeat")) is bool
                and type(event.get("focused")) is bool
                and type(event.get("monotonic_ns")) is int,
                "SDL event transcript contains an unqualified event",
            )
        require(pin.valid(), "SDL process changed across snapshot")
        state["events"] = events[self.offset :]
        state["sequence_start"] = self.offset
        state["sequence_end"] = len(events)
        return state

    def checkpoint(self) -> dict[str, object]:
        """Advance the phase event boundary only after a validated fresh snapshot."""
        state = self.snapshot()
        self.offset = integer(state["sequence_end"])
        return state

    def close(self, *, output_directory: Path | None = None) -> dict[str, object]:
        """Reap normally within three seconds; forced cleanup cannot count as pass."""
        process, pin = self.process, self.pin
        started = time.monotonic_ns()
        output_directory = output_directory or self.output_directory
        result: dict[str, object] = {}
        try:
            if process is not None:
                result.update(
                    pid=process.pid,
                    start=pin.start if pin else None,
                    forced_kill=False,
                    begin_ns=started,
                )
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        result["forced_kill"] = True
                        process.kill()
                        process.wait(timeout=3)
                result["returncode"] = process.returncode
                remaining = 3 - (time.monotonic_ns() - started) / 1_000_000_000
                if self.stderr is not None:
                    raw = (
                        self.stderr.read_complete(timeout=remaining)
                        if remaining > 0
                        else None
                    )
                    observation = self.stderr.observation()
                    original, original_state = self.stderr.snapshot_original()
                    match = (
                        re.fullmatch(
                            rb"XIO:  fatal IO error [0-9]+ \([^\n]+\)"
                            rb' on X server "(:[0-9]+)"\r?\n'
                            rb" +after [0-9]+ requests \([0-9]+ known processed\)"
                            rb" with [0-9]+ events remaining\.\r?\n",
                            raw,
                        )
                        if raw is not None and 0 < len(raw) <= MAX_CONSUMER_STDERR_BYTES
                        else None
                    )
                    stderr_record: dict[str, object] = {
                        **observation,
                        "complete": raw is not None,
                        "kind": "xlib-fatal-io" if match else "unclassified",
                        "display": match[1].decode("ascii") if match else None,
                        "pid": process.pid,
                        "start": pin.start if pin else None,
                        "source": "owned-child-stderr",
                        "expected_display": self.display,
                    }
                    if original_state.get("original_failure") is not None:
                        stderr_record["original_read_failure"] = original_state[
                            "original_failure"
                        ]
                    result["stderr"] = stderr_record
                    if original and output_directory is not None:
                        name = (
                            f"native-transport-{self.role or self.backend}-stderr.log"
                        )
                        retained = original[:MAX_CONSUMER_STDERR_BYTES]
                        publish_bytes(output_directory / name, retained)
                        stderr_record.update(
                            private_path=name,
                            private_bytes=len(retained),
                            private_truncated=original_state["truncated"] is True
                            or len(original) > len(retained),
                        )
        finally:
            with ExitStack() as cleanup:
                if pin is not None:
                    cleanup.callback(pin.close)
                cleanup.callback(self.channel.close)
                if self.stderr is not None:
                    cleanup.callback(self.stderr.close)
                self.pin = None
                self.process = None
                self.stderr = None
        if result:
            result["end_ns"] = time.monotonic_ns()
        return result


MAX_CONSUMER_STDERR_BYTES = 65536


MAX_SNAPSHOT_SECONDS = 5


RGBA_CHANNELS = 4


COLOR_CHANNEL_MAX = 255


PIXEL_TOLERANCE = 3


MAX_SDL_EVENTS = 256
