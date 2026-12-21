"""Run the shared stock receiver cases and finite native SDL diagnostics.

Only fixed-pad edges and closed lifecycle requests cross to the existing root
owner. The application never creates an input target or opens a creator FD.
"""

import base64
import importlib
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from types import FrameType

from batocera_gow.runtime import resources
from batocera_gow.runtime.emulator_lifecycle import PrivateOutput
from batocera_gow.runtime.input_transport import OwnedProcess
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.labwc_session import reject_raw_input_access
from batocera_gow.runtime.native_diagnostics import (
    Desktop,
    DiagnosticError,
    input_permitted,
)
from batocera_gow.runtime.native_frontend import (
    NATIVE_SELECTION,
    capture_native,
    confined_process,
    native_status,
)
from batocera_gow.runtime.native_gamepad import SessionPad
from batocera_gow.runtime.native_keyboard import process_receipt
from batocera_gow.runtime.native_transport_diagnostic import TRANSPORT_CASES
from batocera_gow.runtime.resolution_adapter import ProducerMode, load_producer_mode
from batocera_gow.runtime.resources import publish_bytes, publish_json
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_shortcut_service import (
    POINTER_CASE,
    POINTER_FINISH_SECONDS,
    packet,
    send_packet,
)
from batocera_gow.runtime.stock_shortcut_service import client as native_client
from batocera_gow.runtime.stock_shortcut_service import request as native_request

from .labwc_pointer import prepare_labwc_pointer
from .transport_probe import (
    EVMAPY,
    STATUS,
    CaseRow,
    Event,
    Probe,
    ProbeError,
    Receiver,
    file_identity,
    object_record,
    object_rows,
    require,
    sources,
    wait_for,
)

MAX_CONSUMER_BYTES = 262144
MAX_CONSUMER_STDERR_BYTES = 65536
MAX_SNAPSHOT_SECONDS = 5
RGBA_CHANNELS = 4
COLOR_CHANNEL_MAX = 255
PIXEL_TOLERANCE = 3
MAX_SDL_EVENTS = 256
FILE_MODE_MASK = 0o7777
INODE_IDENTITY_PARTS = 2
POINTER_PREPARATION_SECONDS = 0.05
POINTER_POSITION_TOLERANCE = 2  # wl_fixed and Xwayland root-coordinate rounding.


def request(value: Mapping[str, object]) -> dict[str, object]:
    """Translate an authenticated root refusal into the shared probe failure type."""
    try:
        return native_request(value)
    except RuntimeError as error:
        raise ProbeError(str(error)) from error


def stock_operation(operation: str) -> dict[str, object]:
    """Use the stock lifecycle's operation envelope, not an extension reply."""
    try:
        return native_client(operation)
    except RuntimeError as error:
        raise ProbeError(str(error)) from error


def integer(value: object) -> int:
    """Reject missing process/window identities and booleans at the JSON boundary."""
    require(type(value) is int, "Native diagnostic integer identity missing")
    return int(str(value))


def _pointer_context(state: dict[str, object], name: str) -> dict[str, object]:
    """Project only the selected menu route from the already reached GetDetails."""
    live = state.get("context")
    keys = live.get("keys") if isinstance(live, dict) else None
    shortcut = state.get("shortcut")
    node = shortcut.get("event") if isinstance(shortcut, dict) else None
    mappings = state.get("mappings")
    association: bool | None = None
    if isinstance(node, str) and isinstance(mappings, list):
        matches: list[object] = []
        for mapping in mappings:
            match mapping:
                case [[str(path), *_], [_, dict(actions)]] if path == node:
                    matches.append(actions.get("139"))
        association = matches == ["menu"]
    return {
        "observed_ns": time.monotonic_ns(),
        "trial_context": live.get("name") == name if isinstance(live, dict) else None,
        "menu_is_btn_left": (
            keys.get("menu") in (272, [272]) if isinstance(keys, dict) else None
        ),
        "key_menu_maps_to_menu": association,
    }


def _check_motion_only(
    *, receiver: Receiver, preparation: dict[str, object], events: list[Event]
) -> None:
    if receiver.unknown or any(event["kind"] != "motion" for event in events):
        preparation["status"] = "unexpected-preparation-input"
        message = "Unexpected key or button during LabWC pointer preparation"
        raise ProbeError(message)


def _pointer_preparation_failure(
    result: dict[str, object], error: DiagnosticError | OSError
) -> None:
    result["status"] = "timeout" if isinstance(error, TimeoutError) else "unavailable"
    result["error_class"] = type(error).__name__
    result["error"] = error.errno if isinstance(error, OSError) else str(error)


def _confirm_x11_pointer(
    *, desktop: Desktop, receiver: Receiver, trace: dict[str, object], deadline: float
) -> None:
    target: dict[str, object] = {"route": "owned-x11-core-query-pointer"}
    trace["x11_after_motion"] = target
    try:
        child = desktop.native_pointer_child(deadline=deadline)
    except InterruptedError:
        raise
    except (DiagnosticError, OSError) as error:
        _pointer_preparation_failure(target, error)
    else:
        target["observed_ns"] = time.monotonic_ns()
        target["status"] = (
            "owned-receiver"
            if child and child == receiver.window
            else "other-x11-window"
            if child
            else "root-or-other-screen"
        )
    require(
        target["status"] == "owned-receiver",
        "X11 pointer target was not proven to be the owned receiver",
    )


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
                    "batocera_gow.runtime.native_transport_consumer",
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


class ConsumerDiagnostic:
    """Own the existing eight-consumer algorithm for either selected topology."""

    def __init__(
        self,
        *,
        owner: Probe,
        mode: ProducerMode | None,
        backend: str,
        selection: ImageSelection,
    ) -> None:
        """Share the existing probe's report and independently owned stock sources."""
        require(backend in ("wayland", "x11"), "Unsupported diagnostic backend")
        self.owner = owner
        self.mode = mode
        self.consumer_backend = backend
        self.selection = selection
        self.result = owner.result
        self.source_records = owner.source_records
        self.diagnostic_prepared = False
        self.diagnostic_finished = False
        self.consumers: dict[str, ConsumerProcess] = {}
        self.consumer_cases: list[dict[str, object]] = []
        self.exits: dict[str, object] = {}
        self.consumer_published = False
        self.consumer_result: dict[str, object] = {
            "schema": 1,
            "status": "failed",
            "cases": self.consumer_cases,
            "exits": self.exits,
            "errors": [],
        }

    @property
    def output(self) -> Path | None:
        """Borrow the current output after the probe finishes setup."""
        return self.owner.output

    def observe_legacy_display(self, desktop: Desktop) -> None:
        """Join actual authenticated X11 root geometry to actual producer metadata."""
        require(
            self.consumer_backend == "x11" and self.mode is not None,
            "Legacy display observation requires the selected X11 producer",
        )
        dimensions = desktop.dimensions()
        mode = self.mode
        if mode is None:
            message = "Legacy producer metadata missing"
            raise ProbeError(message)
        require(
            list(dimensions) == [mode.width, mode.height],
            "Actual X11 display differs from GAMESCOPE producer geometry",
        )
        self.consumer_result["producer_observation"] = {
            "source": "gamescope-environment",
            "producer": asdict(mode),
            "display": os.environ.get("DISPLAY"),
            "dimensions": list(dimensions),
        }

    def run_consumers(self) -> None:
        """Execute all original ordered phases with independent per-window proof."""
        if self.consumer_backend == "x11":
            require(
                "producer_observation" in self.consumer_result,
                "Independent legacy X11 geometry observation missing",
            )
        try:
            prepared = request(
                {"command": "prepare-transport-diagnostic"}
                if self.consumer_backend == "x11"
                else {"command": "transport-diagnostic", "operation": "prepare"}
            )
            self.diagnostic_prepared = True
            self.record_preparation(prepared)
            for name in TRANSPORT_CASES:
                if name == "remove-final" and self.consumer_backend == "x11":
                    self.legacy_terminal_phase()
                    return
                self.consumer_phase(name)
            self.consumer_result["status"] = "passed"
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            self.consumer_result["errors"] = [str(error)]
            self.consumer_result["failure_consumers"] = {
                backend: child.latest
                for backend, child in self.consumers.items()
                if child.latest is not None
            }
            raise ProbeError(str(error)) from error
        finally:
            self.finish_consumers()

    def finish_consumers(self) -> None:
        """Attempt every independent child/authority release before publication."""
        failures: list[str] = []
        for backend in list(self.consumers):
            try:
                self.stop_consumer(backend)
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                failures.append(str(error))
        if self.diagnostic_prepared and not self.diagnostic_finished:
            try:
                request({"command": "transport-diagnostic", "operation": "abort"})
                self.diagnostic_finished = True
            except (OSError, RuntimeError, ValueError) as error:
                failures.append(str(error))
        if self.diagnostic_prepared and self.consumer_backend == "wayland":
            self.owner.pad = None
            if isinstance(self.owner, NativeProbe):
                self.owner.generation_running = False
        self.consumer_result["cleanup"] = {
            "status": "failed" if failures else "passed",
            "errors": failures,
        }
        if failures:
            self.consumer_result["status"] = "failed"
            self.result["status"] = "failed"
        self.publish_consumers()

    def record_preparation(self, prepared: dict[str, object]) -> None:
        """Join the actual app-owned shortcut and selected five-case SAME final."""
        if self.consumer_backend == "x11":
            process = self.owner.evmapy
            child = object_record(object_record(prepared.get("shortcut")).get("child"))
            require(
                process is not None
                and process.poll() is None
                and process.pid == child.get("pid"),
                "Legacy prepared shortcut is not the owned live child",
            )
            if process is None:
                message = "Legacy owned shortcut process missing"
                raise ProbeError(message)
            pin = OwnedProcess(process.pid)
            try:
                require(
                    pin.start == child.get("start") and pin.valid(),
                    "Legacy shortcut start changed across preparation",
                )
            finally:
                pin.close()
        self.consumer_result["binding"] = object_record(prepared["binding"])
        self.consumer_result["prepare"] = {
            key: value
            for key, value in prepared.items()
            if key not in ("ok", "command")
        }
        require(
            prepared.get("phase") == "prepared"
            and self.source_records
            and object_record(prepared.get("final")).get("source")
            == self.source_records[0],
            "Native eight did not retain the selected five-case SAME final",
        )

    def consumer_roles(self) -> tuple[str, str]:
        """Return logical roles without calling either legacy window Wayland."""
        return (
            ("foreground", "cover")
            if self.consumer_backend == "x11"
            else ("wayland", "x11")
        )

    def new_consumer(self, role: str) -> ConsumerProcess:
        """Launch the maintained consumer with selected producer provenance."""
        require(self.mode is not None, "Configured consumer producer mode missing")
        if self.mode is None:
            message = "Configured consumer producer mode missing"
            raise ProbeError(message)
        if self.consumer_backend == "x11":
            return ConsumerProcess(
                backend="x11", mode=self.mode, role=role, selection=self.selection
            )
        return ConsumerProcess(backend=role, mode=self.mode, selection=self.selection)

    def wait_focus(
        self,
        row: dict[str, object],
        backend: str,
        *,
        focused: bool,
        budget_ns: int,
        before_ns: int | None = None,
    ) -> None:
        """Retain raw neutral focus observations inside one original absolute budget."""
        consumer = self.consumers[backend]
        started = time.monotonic_ns() if before_ns is None else before_ns
        deadline = started + budget_ns
        stage: dict[str, object] = {
            "backend": backend,
            "focused": focused,
            "status": "failed",
            "before_ns": started,
            "snapshot": None,
        }
        if self.consumer_backend == "x11":
            stage["role"] = backend
            stage["backend"] = "x11"
        stages = row["focus"]
        if not isinstance(stages, list):
            message = "SDL focus stage list missing"
            raise ProbeError(message)
        stages.append(stage)
        try:
            while True:
                remaining = deadline - time.monotonic_ns()
                require(remaining > 0, "SDL focus original absolute deadline expired")
                try:
                    state = consumer.snapshot(
                        timeout=min(5.0, remaining / 1_000_000_000)
                    )
                except TimeoutError:
                    # Continue the same pending read. Never resend or restart
                    # acquisition.
                    if consumer.pending_snapshot_ns is None:
                        raise
                    continue
                stage["snapshot"] = state
                observed = time.monotonic_ns()
                require(
                    observed <= deadline,
                    "SDL focus observation exceeded original absolute deadline",
                )
                require(
                    started <= integer(state.get("sampled_ns")) <= observed,
                    "SDL focus sample lies outside its stage",
                )
                require(
                    state["space_held"] is False
                    and not state["events"]
                    and state["sequence_start"]
                    == state["sequence_end"]
                    == consumer.offset,
                    "SDL focus wait observed held SPACE or unconsumed key events",
                )
                if state["focused"] is focused:
                    stage["after_ns"] = time.monotonic_ns()
                    require(
                        integer(stage["after_ns"]) <= deadline,
                        "SDL focus completion exceeded original absolute deadline",
                    )
                    stage["status"] = "passed"
                    return
                remaining = deadline - time.monotonic_ns()
                if remaining > 0:
                    time.sleep(min(0.02, remaining / 1_000_000_000))
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            stage["error"] = str(error)
            raise
        finally:
            if stage["status"] != "passed":
                stage["after_ns"] = time.monotonic_ns()
                stage["snapshot"] = consumer.latest

    def stop_consumer(self, backend: str) -> None:
        """Retain independent child exit before accepting completion or focus return."""
        consumer = self.consumers.pop(backend)
        exit_record = consumer.close(
            output_directory=self.output.parent if self.output is not None else None
        )
        self.exits[backend] = exit_record
        terminal = self.consumer_cases[-1] if self.consumer_cases else {}
        observation = object_record(terminal.get("terminal_observation", {}))
        stderr = object_record(exit_record.get("stderr", {}))
        terminal_display_loss = (
            self.consumer_backend == "x11"
            and backend == "foreground"
            and self.diagnostic_finished
            and self.consumer_result.get("status") == "terminal-fault"
            and terminal.get("status") == "terminal-fault"
            and terminal.get("held_release") in ("observed", "unobserved")
            and (
                object_record(terminal.get("root_phase")).get("status")
                == "terminal-fault"
                if "root_phase" in terminal
                else bool(terminal.get("root_reply_error"))
            )
            and 0
            < int(str(observation.get("before_ns", 0)))
            <= int(str(observation.get("parent_stopped_ns", 0)))
            <= int(str(observation.get("deadline_ns", 0)))
            == int(str(observation.get("before_ns", 0))) + 2_000_000_000
            and exit_record.get("returncode") == 1
            and stderr.get("source") == "owned-child-stderr"
            and stderr.get("pid") == exit_record.get("pid")
            and stderr.get("start") == exit_record.get("start")
            and stderr.get("kind") == "xlib-fatal-io"
            and stderr.get("display") == consumer.display == ":0"
            and stderr.get("complete") is True
            and stderr.get("eof") is True
            and stderr.get("overflow") is False
            and stderr.get("read_failed") is False
            and stderr.get("cancelled") is False
            and stderr.get("draining") is False
        )
        require(
            (exit_record.get("returncode") == 0 or terminal_display_loss)
            and exit_record.get("forced_kill") is False
            and 0
            < int(str(exit_record.get("begin_ns", 0)))
            <= int(str(exit_record.get("end_ns", 0)))
            <= int(str(exit_record.get("begin_ns", 0))) + 3_000_000_000,
            "SDL consumer exit/reap or terminal display-loss provenance failed",
        )
        if terminal_display_loss:
            exit_record["lifecycle"] = "required-daemon-terminal-display-loss"

    def prepare_consumer_focus(self, name: str, row: dict[str, object]) -> None:
        """Acquire initial and switched focus within the original stage budgets."""
        foreground, cover = self.consumer_roles()
        if name == "normal-native-initial":
            child = self.new_consumer(foreground)
            self.consumers[foreground] = child
            self.wait_focus(
                row=row,
                backend=foreground,
                focused=True,
                budget_ns=10_000_000_000,
                before_ns=child.launched_ns,
            )
        elif name == "normal-x11-active":
            child = self.new_consumer(cover)
            self.consumers[cover] = child
            self.wait_focus(
                row=row,
                backend=cover,
                focused=True,
                budget_ns=10_000_000_000,
                before_ns=child.launched_ns,
            )
            self.wait_focus(
                row=row, backend=foreground, focused=False, budget_ns=3_000_000_000
            )
        elif name == "normal-native-return":
            self.stop_consumer(cover)
            self.wait_focus(
                row=row, backend=foreground, focused=True, budget_ns=5_000_000_000
            )

    def observe_legacy_terminal_release(
        self,
        *,
        row: dict[str, object],
        root: dict[str, object],
        foreground: str,
        deadline: int,
        timing: dict[str, object],
    ) -> int | None:
        """Observe release only while the application has not received SIGTERM."""
        while timing["parent_stopped_ns"] is None:
            snapshots: dict[str, dict[str, object]] = {}
            row["consumers"] = snapshots
            for role, consumer in self.consumers.items():
                if timing["parent_stopped_ns"] is not None:
                    return None
                remaining = deadline - time.monotonic_ns()
                require(remaining > 0, "Legacy terminal release deadline expired")
                try:
                    state = consumer.snapshot(
                        timeout=min(1.0, remaining / 1_000_000_000),
                        deadline_ns=deadline,
                    )
                except (OSError, RuntimeError):
                    if timing["parent_stopped_ns"] is not None:
                        return None
                    raise
                # A reply received after shutdown cannot establish pre-stop
                # delivery, even if the child's event timestamp is earlier.
                if timing["parent_stopped_ns"] is not None:
                    return None
                snapshots[role] = state
                observed = time.monotonic_ns()
                require(
                    observed <= deadline,
                    "Legacy terminal release exceeded original absolute deadline",
                )
                require(
                    integer(root["end_monotonic_ns"])
                    <= integer(state["sampled_ns"])
                    <= observed,
                    "Legacy terminal sample lies outside its root phase",
                )
            if all(
                [event["action"] for event in object_rows(state["events"])]
                == (["release"] if role == foreground else [])
                and state["space_held"] is False
                and state["focused"] is (role == foreground)
                and all(
                    event["repeat"] is False
                    and event["focused"] is True
                    and integer(root["begin_monotonic_ns"])
                    <= integer(event["monotonic_ns"])
                    <= integer(state["sampled_ns"])
                    for event in object_rows(state["events"])
                )
                for role, state in snapshots.items()
            ):
                observed = time.monotonic_ns()
                if timing["parent_stopped_ns"] is not None:
                    return None
                require(
                    observed <= deadline,
                    "Legacy terminal release exceeded original absolute deadline",
                )
                return observed
            remaining = deadline - time.monotonic_ns()
            require(remaining > 0, "Legacy terminal release deadline expired")
            time.sleep(min(0.025, remaining / 1_000_000_000))
        return None

    def legacy_terminal_request(
        self, row: dict[str, object], timing: dict[str, object]
    ) -> dict[str, object] | None:
        """Retain a reply or its loss; only the HOST can qualify independent death."""
        try:
            response = request(
                {"command": "transport-diagnostic", "operation": "remove-final"}
            )
        except (OSError, RuntimeError, ValueError) as error:
            if timing["parent_stopped_ns"] is None:
                raise
            row["root_reply_error"] = str(error)
            return None
        root = object_record(response.get("record"))
        row["root_phase"] = root
        prepared = object_record(self.consumer_result["prepare"])
        final = object_record(prepared["final"])
        creator = object_record(final["creator"])
        removal = object_record(root.get("removal"))
        require(
            response.get("status") == "terminal-fault"
            and root.get("name") == "remove-final"
            and root.get("status") == "terminal-fault"
            and root.get("final") == final
            and root.get("worker") == prepared["worker"]
            and integer(creator["pid"]) > 0
            and integer(creator["start"]) > 0
            and removal.get("creator") == creator
            and removal.get("signal") == signal.SIGKILL
            and removal.get("lifecycle") == "required-daemon-terminal-fault",
            "Legacy required-daemon fault was not acknowledged",
        )
        return root

    def legacy_terminal_phase(self) -> None:
        """Fault the real required daemon; retain release only if actually seen."""
        started = time.monotonic_ns()
        deadline = started + 2_000_000_000
        observation: dict[str, object] = {
            "before_ns": started,
            "deadline_ns": deadline,
            "release_observed_ns": None,
            "parent_stopped_ns": None,
        }
        row: dict[str, object] = {
            "name": "remove-final",
            "status": "failed",
            "lifecycle": "required-daemon-terminal-fault",
            "held_release": "unobserved",
            "consumers": {},
            "terminal_observation": observation,
            "focus": [],
            "phase_boundary": {"before_ns": started},
        }
        self.consumer_cases.append(row)
        # Even interruption during the request must not send an abort/complete
        # to a session whose required process has deliberately been destroyed.
        self.diagnostic_finished = True
        stopped: int | None = None
        previous_handler = signal.getsignal(signal.SIGTERM)

        def parent_stopped(_signum: int, _frame: FrameType | None) -> None:
            nonlocal stopped
            if stopped is None:
                stopped = time.monotonic_ns()
                observation["parent_stopped_ns"] = stopped

        signal.signal(signal.SIGTERM, parent_stopped)
        try:
            root = self.legacy_terminal_request(row, observation)
            foreground, _cover = self.consumer_roles()
            require(
                foreground in self.consumers,
                "Legacy terminal foreground consumer is not registered",
            )
            require(
                time.monotonic_ns() <= deadline,
                "Legacy terminal request exceeded original absolute deadline",
            )
            if root is not None:
                require(
                    started
                    <= integer(root["begin_monotonic_ns"])
                    <= integer(root["end_monotonic_ns"])
                    <= time.monotonic_ns(),
                    "Legacy terminal root phase is outside consumer observation",
                )
                released = self.observe_legacy_terminal_release(
                    row=row,
                    root=root,
                    foreground=foreground,
                    deadline=deadline,
                    timing=observation,
                )
                if released is not None and (stopped is None or released <= stopped):
                    observation["release_observed_ns"] = released
                    row["held_release"] = "observed"
            while stopped is None:
                remaining = deadline - time.monotonic_ns()
                require(remaining > 0, "Legacy terminal parent-stop deadline expired")
                time.sleep(min(0.025, remaining / 1_000_000_000))
            require(
                started <= stopped <= deadline,
                "Legacy terminal parent stop exceeded original absolute deadline",
            )
            row["status"] = "terminal-fault"
            self.consumer_result["status"] = "terminal-fault"
        finally:
            signal.signal(signal.SIGTERM, previous_handler)
            row["phase_boundary"] = {
                **object_record(row["phase_boundary"]),
                "after_ns": time.monotonic_ns(),
            }

    def consumer_phase(self, name: str) -> None:
        """Compare exact event deltas and SDL held/focus state around root action."""
        row: dict[str, object] = {"name": name, "status": "failed", "focus": []}
        self.consumer_cases.append(row)
        self.prepare_consumer_focus(name, row)
        before = time.monotonic_ns()
        row["phase_boundary"] = {"before_ns": before}
        foreground, cover = self.consumer_roles()
        focused = cover if name == "normal-x11-active" else foreground
        initial = {
            key: consumer.checkpoint() for key, consumer in self.consumers.items()
        }
        row["consumers"] = initial
        require(
            all(not value["events"] for value in initial.values()),
            "Unconsumed events before diagnostic phase",
        )
        if name == "complete":
            require(
                all(value["space_held"] is False for value in initial.values()),
                "SDL held state at completion",
            )
            self.stop_consumer(foreground)
        response = request({"command": "transport-diagnostic", "operation": name})
        root = object_record(response.get("record"))
        row["root_phase"] = root
        require(
            root.get("name") == name
            and root.get("status") == "passed"
            and integer(root.get("begin_monotonic_ns")) >= before,
            "Root diagnostic phase failed or mismatched",
        )
        prepared = object_record(self.consumer_result.get("prepare"))
        self.wait_removed_legacy_source(name=name, row=row, prepared=prepared)
        require(
            root.get("final") == prepared.get("final")
            and root.get("compositor") == prepared.get("compositor")
            and root.get("worker") == prepared.get("worker")
            and root.get("admission") == prepared.get("admission"),
            "Root phase changed SAME final/compositor/admission identity",
        )
        events = object_record(root.get("events"))
        normal = name.startswith("normal-")
        shortcut_expected = [
            [1, 139, value]
            for value in ((1, 0) if normal else (1,) if name == "hold-source" else ())
        ]
        final_expected = [
            [1, 57, value]
            for value in (
                (1, 0)
                if normal
                else (1,)
                if name in ("hold-source", "hold-final")
                else (0,)
                if name == "remove-source"
                else ()
            )
        ]
        require(
            (
                events.get("shortcut") in ([], [[1, 139, 0]])
                if name == "remove-source"
                else events.get("shortcut") == shortcut_expected
            )
            and (
                events.get("final") in ([], [[1, 57, 0]])
                if name == "remove-final"
                else events.get("final") == final_expected
            )
            and root.get("active_keys")
            == {
                "shortcut": [139] if name == "hold-source" else [],
                "final": [57] if name in ("hold-source", "hold-final") else [],
            }
            and root.get("device_removed")
            == {
                "shortcut": name
                in ("remove-source", "hold-final", "remove-final", "complete"),
                "final": name in ("remove-final", "complete"),
            },
            "Root kernel events, held state or removal differ from the diagnostic",
        )
        expected = (
            ["press", "release"]
            if name.startswith("normal-")
            else ["press"]
            if name in ("hold-source", "hold-final")
            else ["release"]
            if name in ("remove-source", "remove-final")
            else []
        )
        held = name in ("hold-source", "hold-final")
        snapshots: dict[str, dict[str, object]] = initial if name == "complete" else {}
        if name != "complete":

            def observed() -> bool:
                snapshots.update(
                    {
                        key: consumer.snapshot()
                        for key, consumer in self.consumers.items()
                    }
                )
                row["consumers"] = dict(snapshots)
                return all(
                    len(object_rows(state["events"]))
                    >= (len(expected) if key == focused else 0)
                    and state["space_held"] is (held if key == focused else False)
                    for key, state in snapshots.items()
                )

            wait_for("SDL diagnostic consumer events and held state", observed, 2)
            # Preserve a quiet interval inside the original consumer deadline.
            time.sleep(0.08)
            snapshots = {
                key: consumer.checkpoint() for key, consumer in self.consumers.items()
            }
        row["consumers"] = snapshots
        for backend, state in snapshots.items():
            consumer_events = object_rows(state["events"])
            require(
                [event["action"] for event in consumer_events]
                == (expected if backend == focused else [])
                and all(
                    event["repeat"] is False and event["focused"] is True
                    for event in consumer_events
                )
                and all(
                    integer(root["begin_monotonic_ns"])
                    <= integer(event["monotonic_ns"])
                    <= integer(state["sampled_ns"])
                    for event in consumer_events
                )
                and state["focused"] is (backend == focused)
                and state["space_held"] is (held if backend == focused else False),
                "SDL exact-once/focus/nonrepeat/held-state assertion failed",
            )
        after = time.monotonic_ns()
        require(
            integer(root.get("end_monotonic_ns")) <= after,
            "Root phase boundary is outside consumer observation",
        )
        row["phase_boundary"] = {"before_ns": before, "after_ns": after}
        row["status"] = "passed"
        if name == "complete":
            self.diagnostic_finished = True
            self.result["status"] = "passed"

    def wait_removed_legacy_source(
        self, *, name: str, row: dict[str, object], prepared: dict[str, object]
    ) -> None:
        """Leave wait ownership with the app and require the pinned SIGKILL result."""
        if self.consumer_backend != "x11" or name != "remove-source":
            return
        process = self.owner.evmapy
        child = object_record(object_record(prepared.get("shortcut")).get("child"))
        require(
            process is not None and process.pid == child.get("pid"),
            "Legacy shortcut wait belongs to another creator",
        )
        if process is None:
            message = "Legacy shortcut process missing"
            raise ProbeError(message)
        returncode = process.wait(timeout=2)
        row["source_wait"] = {
            "pid": process.pid,
            "start": child.get("start"),
            "returncode": returncode,
            "forced_kill": False,
        }
        require(
            returncode == -signal.SIGKILL,
            "Legacy shortcut did not exit by pinned SIGKILL",
        )
        self.owner.stop_evmapy()

    def publish_consumers(self) -> None:
        """Publish bounded exclusive bytes and reference them from the main report."""
        if self.output is None:
            return
        self.consumer_result["not_run_cases"] = [
            name
            for name in TRANSPORT_CASES
            if name not in {row["name"] for row in self.consumer_cases}
        ]
        data = (
            json.dumps(self.consumer_result, sort_keys=True, indent=2) + "\n"
        ).encode("utf-8")
        require(
            len(data) <= MAX_CONSUMER_BYTES,
            "Native consumer evidence exceeds byte bound",
        )
        path = self.output.parent / "native-transport-consumers.json"
        publish_bytes(path, data)
        self.consumer_published = True
        self.result["native_transport"] = {
            "path": path.name,
            "bytes": len(data),
            "status": self.consumer_result["status"],
            "binding": self.consumer_result.get("binding"),
        }


class NativeProbe(Probe):
    """Replace producer/display/context primitives, not the five scenario bodies."""

    def __init__(self) -> None:
        """Keep initialization free of native effects like the legacy probe."""
        super().__init__()
        self.consumer_diagnostic = ConsumerDiagnostic(
            owner=self, mode=None, backend="wayland", selection=NATIVE_SELECTION
        )
        self.desktop: Desktop | None = None
        self.compositor: OwnedProcess | None = None
        self.mode: ProducerMode | None = None
        self.context_observation: dict[str, object] | None = None
        self.initial_context: dict[str, object] | None = None
        self.original_include_common = True
        self.generation_running = False
        self.pointer_trace: dict[str, object] | None = None
        self.pointer_arm_pending = False
        self.pointer_context: dict[str, object] | None = None
        self.result["requirements"] = [
            "Bound installed non-root cap-free/NNP receiver and renewable host lease",
            (
                "Root-owned fixed suite pad, stock generations and "
                "SAME sole-final LabWC route"
            ),
            (
                "Authenticated actual stock-Xwayland listener and "
                "immutable native capture geometry"
            ),
        ]
        self.result["limits"] = [
            (
                "Server-side synthetic controller observations do not prove "
                "physical client or Guide forwarding"
            ),
            (
                "Five-case source loss is graceful SIGTERM; named native "
                "eight-case destruction is a separate diagnostic"
            ),
            "Only the owned X11 receiver and two owned SDL windows are observed",
            (
                "Root evidence is independently collected and joined by the host, "
                "not accepted from app status"
            ),
        ]

    def stock_state(self) -> dict[str, object]:
        """Observe actual root stock generation/context state without file access."""
        return request({"command": "stock-state"})

    def status(self) -> dict[str, object]:
        """Retain the unchanged sole-final native admission predicate."""
        data = native_status(STATUS)
        require(data is not None, "Native sole-final admission status missing")
        return data if data is not None else {}

    def setup(self) -> None:
        """Authenticate the selected native session before fixed-pad construction."""
        destination = os.environ.get("GOW_INPUT_TRIAL_RESULTS")
        require(
            destination and Path(destination).is_absolute(),
            "Native results directory missing",
        )
        directory = Path(destination or "")
        require(directory.is_dir(), "Native results directory does not exist")
        self.output = directory / "transport-probe.json"
        require(
            not self.output.exists() and not self.output.is_symlink(),
            "Existing receiver report",
        )
        require(
            os.getuid() != 0 and Path("/.dockerenv").exists(),
            "Native receiver requires stock app identity",
        )
        self.record_evidence()
        credentials = object_record(self.result["app_credentials"])
        require(
            all(
                int(str(credentials[key]), 16) == 0
                for key in ("CapEff", "CapPrm", "CapAmb")
            )
            and credentials["NoNewPrivs"] == "1",
            "Native receiver is not cap-free/NNP",
        )
        try:
            reject_raw_input_access()
        except RuntimeError as error:
            raise ProbeError(str(error)) from error
        publish_json(
            directory / "startup.json",
            {"uid": os.getuid(), "gid": os.getgid(), "mode": "stock-receivers"},
        )
        self.wait_operator_gate(directory)
        status = self.status()
        self.source_records.extend(sources(status))
        compositor = OwnedProcess(integer(status["compositor_pid"]))
        self.compositor = compositor
        require(
            compositor.start == status["compositor_start"],
            "Native compositor start changed",
        )
        receiver_identity = confined_process(
            os.getpid(), uid=os.getuid(), gid=os.getgid(), ancestor=compositor.pid
        )
        self.consumer_diagnostic.consumer_result["receiver"] = receiver_identity
        self.result["native_receiver"] = receiver_identity
        self.desktop = Desktop(native_compositor=compositor)
        mode_file = os.environ.get("GOW_SESSION_MODE_FILE")
        require(mode_file, "Native immutable producer mode receipt missing")
        self.mode = load_producer_mode(Path(mode_file or ""))
        self.evdev = importlib.import_module("evdev")
        require(
            EVMAPY.is_dir()
            and not EVMAPY.is_symlink()
            and not list(EVMAPY.glob("*.json")),
            "Existing native controller configuration exceeds receiver ownership",
        )
        state = self.stock_state()
        require(
            state.get("shortcut") is None, "Preexisting stock generation is not owned"
        )
        self.save_initial_context(state)
        self.work = Path(tempfile.mkdtemp(prefix="gow-input-trial-", dir="/var/run"))
        self.work_identity = file_identity(self.work)
        self.receiver = Receiver(desktop=self.desktop)
        self.new_pad()
        self.start_evmapy()

    def new_pad(self) -> None:
        """Create the fixed root source and an app-owned stock-derived mapping."""
        require(self.pad is None, "Cannot replace live native pad")
        reply = request({"command": "suite-pad", "operation": "create"})
        self.pad = SessionPad(request=self._pad_request)
        source = object_record(reply["source"])
        self.source_records.append(source)
        node = source.get("node")
        require(
            isinstance(node, str) and Path(str(node)).parent == Path("/dev/input"),
            "Root suite pad lacks its actual event node",
        )
        self.pad_node = str(node)
        self.write_pad_configuration(Path(self.pad_node).name)

    def _pad_request(self, value: Mapping[str, object]) -> dict[str, object]:
        # Arm inside the existing Guide write request. No separate readiness
        # handshake or observed input is required to send the original chord.
        trace = self.pointer_trace
        if trace is None:
            return native_request(value)
        if self.pointer_arm_pending and value.get("operation") == "edge":
            self.pointer_arm_pending = False
            value = {**value, "observe_pointer": True}
        result = native_request(value)
        if "pointer_before_release" in result:
            trace["before_release"] = result["pointer_before_release"]
            trace["armed"] = result.get("pointer_armed")
        return result

    def _prepare_pointer_button(self) -> None:
        trace = self.pointer_trace
        if trace is None:
            super()._prepare_pointer_button()
            return
        preparation: dict[str, object] = {
            "route": "private-labwc-virtual-pointer",
            "status": "unavailable",
        }
        trace["preparation"] = preparation
        desktop, compositor, mode = self.desktop, self.compositor, self.mode
        if desktop is None or compositor is None or mode is None:
            message = "Owned LabWC, X11 display or producer mode is missing"
            raise ProbeError(message)
        receiver = self.active_receiver()
        deadline = time.monotonic() + POINTER_PREPARATION_SECONDS
        try:
            require(
                desktop.dimensions() == (mode.width, mode.height),
                "Owned X11 dimensions differ from the pointer preparation mode",
            )
            _check_motion_only(
                receiver=receiver, preparation=preparation, events=receiver.read()
            )
            x, y = prepare_labwc_pointer(
                compositor=compositor, mode=mode, deadline=deadline
            )
        except InterruptedError:
            raise
        except (DiagnosticError, OSError) as error:
            _pointer_preparation_failure(preparation, error)
            message = "LabWC pointer preparation did not complete"
            raise ProbeError(message) from error
        preparation["status"] = "motion-not-observed"
        preparation["expected_position"] = [x, y]
        self._observe_prepared_motion(
            receiver=receiver,
            preparation=preparation,
            position=(x, y),
            deadline=deadline,
        )
        _confirm_x11_pointer(
            desktop=desktop, receiver=receiver, trace=trace, deadline=deadline
        )
        _check_motion_only(
            receiver=receiver,
            preparation=preparation,
            events=receiver.collect(max(0.0, deadline - time.monotonic())),
        )

    @staticmethod
    def _observe_prepared_motion(
        *,
        receiver: Receiver,
        preparation: dict[str, object],
        position: tuple[int, int],
        deadline: float,
    ) -> None:
        x, y = position
        while (remaining := deadline - time.monotonic()) > 0:
            input_permitted()
            events = receiver.read()
            _check_motion_only(
                receiver=receiver, preparation=preparation, events=events
            )
            for event in events:
                if (
                    event["kind"] == "motion"
                    and max(abs(event["x"] - x), abs(event["y"] - y))
                    <= POINTER_POSITION_TOLERANCE
                    and time.monotonic() < deadline
                ):
                    preparation["status"] = "owned-receiver-motion"
                    preparation["motion"] = event
                    return
            time.sleep(min(0.005, remaining))
        message = "Owned X11 receiver did not observe LabWC pointer motion"
        raise ProbeError(message)

    def pointer_button(self, row: CaseRow) -> None:
        """Establish the pointer with motion before the unchanged stock click."""
        if self.selected_case != POINTER_CASE:
            super().pointer_button(row)
            return
        trace: dict[str, object] = {"schema": 1, "status": "not-armed"}
        if self.pointer_context is not None:
            trace["context_before_canary"] = self.pointer_context
        row["pointer_observation"] = trace
        self.pointer_trace = trace
        self.pointer_arm_pending = True
        try:
            super().pointer_button(row)
        finally:
            try:
                if not self.pointer_arm_pending:
                    self._finish_pointer_observation(trace)
            finally:
                self.pointer_trace = None
                self.pointer_arm_pending = False

    @staticmethod
    def _finish_pointer_observation(trace: dict[str, object]) -> None:
        try:
            result = native_request(
                {"command": "suite-pad", "operation": "pointer-finish"},
                timeout=POINTER_FINISH_SECONDS,
            )
        except InterruptedError:
            raise
        except (OSError, ValueError, RuntimeError) as error:
            trace["status"] = "finish-unavailable"
            trace["error_class"] = type(error).__name__
            if isinstance(error, OSError):
                trace["errno"] = error.errno
        else:
            trace.update(
                (key, result[key])
                for key in ("status", "armed", "after_action")
                if key in result
            )

    def start_evmapy(self) -> None:
        """Start existing root stock generation and qualify its real source/config."""
        require(not self.generation_running, "Native stock generation already active")
        stock_operation("start")
        self.generation_running = True
        shortcut = object_record(self.stock_state()["shortcut"])
        source = object_record(shortcut["source"])
        require(
            shortcut.get("phase") == "running" and shortcut.get("output") == "usable",
            "Native stock generation has no usable actual source",
        )
        self.source_records.append(source)
        sysname = source.get("sysname")
        require(isinstance(sysname, str), "Actual native shortcut sysname missing")
        self.shortcut_sysname = str(sysname)
        configuration = object_rows(shortcut.get("configuration"))
        require(
            self.pad_config is not None and len(configuration) == 1,
            "Native stock controller ownership is not exclusive",
        )
        config = configuration[0]
        if self.pad_config is not None:
            info = self.pad_config.lstat()
            require(
                config.get("name") == self.pad_config.name
                and config.get("device") == info.st_dev
                and config.get("inode") == info.st_ino
                and config.get("content")
                == self.pad_config.read_text(encoding="utf-8"),
                "Root stock configuration differs from owned controller mapping",
            )

    def stop_evmapy(self, *, graceful: bool = False) -> None:
        """Require actual root reaping/removal, not an application process echo."""
        if not self.generation_running:
            return
        response = stock_operation("stop")
        stopped = object_record(response.get("last_stop"))
        self.process_records.append(stopped)
        self.generation_running = False
        require(
            self.stock_state().get("shortcut") is None,
            "Native shortcut source remains active",
        )
        cleanup = object_record(stopped.get("cleanup"))
        require(
            all(
                cleanup.get(key) is True
                for key in (
                    "node_absent",
                    "sysfs_absent",
                    "metadata_absent",
                    "socket_absent",
                    "publication_absent",
                    "final_neutral",
                )
            ),
            "Native stock source cleanup incomplete",
        )
        if graceful:
            require(
                stopped.get("returncode") == 0 and stopped.get("forced_kill") is False,
                "Stock generation did not complete graceful SIGTERM cleanup",
            )

    def release_pad_configuration(self) -> None:
        """Let existing root clear enforce its actual generation ownership receipt."""
        stock_operation("clear")
        config = self.pad_config
        require(
            config is not None and not config.exists() and not config.is_symlink(),
            "Owned native stock configuration was not cleared",
        )
        if config is not None:
            del self.owned_files[config]
        self.pad_config = None

    def context_file(self, state: dict[str, object]) -> dict[str, object] | None:
        """Validate root-observed full context identity and exact encoded bytes."""
        value = state.get("context_file")
        if value is None:
            return None
        observation = object_record(value)
        raw = observation.get("bytes_base64")
        require(isinstance(raw, str), "Root context bytes observation missing")
        content = base64.b64decode(str(raw), validate=True)
        require(
            len(content) == observation.get("size")
            and json.loads(content) == observation.get("value")
            and observation.get("uid") in (0, os.getuid())
            and observation.get("nlink") == 1
            and 0 <= integer(observation.get("mode")) <= FILE_MODE_MASK
            and not integer(observation.get("mode")) & 0o022,
            "Root context identity/bytes observation is unsafe",
        )
        identity = observation.get("identity")
        require(
            isinstance(identity, list)
            and len(identity) == INODE_IDENTITY_PARTS
            and all(type(part) is int for part in identity),
            "Root context inode identity missing",
        )
        return observation

    def persisted_value(self, observation: dict[str, object]) -> dict[str, object]:
        """Read stock44's saved context envelope without altering its pinned bytes."""
        value = object_record(observation["value"])
        return object_record(value.get("context"))

    def save_initial_context(self, state: dict[str, object]) -> None:
        """Pin the complete live baseline, including stock common-key resolution."""
        context = object_record(state.get("context"))
        require(
            isinstance(context.get("name"), str)
            and isinstance(context.get("keys"), dict),
            "Initial stock live context is missing or invalid",
        )
        observation = self.context_file(state)
        include_common = (
            object_record(observation["value"]).get("include_common", True)
            if observation is not None
            else True
        )
        if not isinstance(include_common, bool):
            message = "Saved stock common-context selection is invalid"
            raise ProbeError(message)
        self.original_context = (
            self.persisted_value(observation) if observation is not None else None
        )
        self.original_include_common = include_common
        self.context_observation = observation
        self.initial_context = context
        self.context_saved = True

    def require_context_ownership(self) -> None:
        """Reject in-place edits and foreign replacements before any SetContext."""
        require(
            self.context_file(self.stock_state()) == self.context_observation,
            "hotkeygen context changed outside the owned probe",
        )

    def remember_context(
        self, name: str, mappings: Mapping[str, str | list[str]]
    ) -> None:
        """Pin root-observed persisted bytes only after actual stock shortcuts agree."""
        state = self.stock_state()
        observation = self.context_file(state)
        require(observation is not None, "Stock context file observation missing")
        if observation is None:
            return
        context = self.persisted_value(observation)
        require(
            context.get("name") == name
            and self.context_actions(object_record(context.get("keys")))
            == self.context_actions(mappings),
            "Stock command did not leave the requested owned native context",
        )
        self.context_observation = observation
        if self.selected_case == POINTER_CASE and name == "trial-chord-one":
            self.pointer_context = _pointer_context(state, name)

    def restore_context(self) -> None:
        """Restore through the app stock API and independently observe actual reset."""
        if not self.context_saved or not self.context_changed:
            return
        self.require_context_ownership()
        require(
            self.initial_context is not None,
            "Initial stock live context was not observed",
        )
        if self.original_context is None:
            self.command(["/usr/bin/hotkeygen", "--default-context"])
        else:
            self.command(
                [
                    "/usr/bin/hotkeygen",
                    *([] if self.original_include_common else ["--disable-common"]),
                    "--new-context",
                    str(self.original_context["name"]),
                    json.dumps(self.original_context["keys"], sort_keys=True),
                ]
            )
        state = self.stock_state()
        live = object_record(state["context"])
        require(
            live == self.initial_context,
            "Actual stock context was not restored",
        )
        self.context_observation = self.context_file(state)
        self.context_changed = False
        self.result["context_restored"] = {
            "status": "passed",
            "context": live,
            "context_file": self.context_observation,
        }

    def capture_case(self, name: str) -> dict[str, object]:
        """Use actual stock grim and the startup-owned immutable producer mode."""
        require(
            self.output is not None and self.mode is not None,
            "Native capture mode missing",
        )
        if self.output is None or self.mode is None:
            message = "Native capture destination missing"
            raise ProbeError(message)
        return capture_native(self.output.parent / (name + ".png"), self.mode)

    def run(self) -> None:
        """Run the unchanged five bodies, restore stock state, then destroy last."""
        super().run_receiver_cases()
        if self.selected_case is not None:
            self.result["native_transport"] = {
                "status": "not-run",
                "reason": "selected receiver scenario is not full transport acceptance",
            }
            return
        require(
            len(self.cases) == len(RECEIVER_CASES)
            and all(row["status"] == "passed" for row in self.cases),
            "Native eight requires all five receiver cases",
        )
        self.stop_evmapy()
        self.close_pad()
        self.release_pad_configuration()
        self.restore_context()
        failures = self.close_receiver()
        require(not failures, "Five-case receiver cleanup failed")
        self.new_pad()
        self.start_evmapy()
        self.consumer_diagnostic.mode = self.mode
        self.consumer_diagnostic.run_consumers()

    def close(self) -> None:
        """Retain independent input, display, pin and partial-evidence teardown."""
        failures: list[str] = []
        driver = self.consumer_diagnostic
        if driver.diagnostic_prepared and not driver.diagnostic_finished:
            try:
                request({"command": "transport-diagnostic", "operation": "abort"})
                driver.diagnostic_finished = True
            except (OSError, ValueError, RuntimeError) as error:
                failures.append(str(error))
        super().close()
        for resource in (self.desktop, self.compositor):
            if resource is not None:
                try:
                    resource.close()
                except (OSError, RuntimeError) as error:
                    failures.append(str(error))
        self.desktop = None
        self.compositor = None
        if failures:
            cleanup = object_record(self.result["cleanup"])
            previous = cleanup.get("errors")
            cleanup["errors"] = (
                [str(error) for error in previous]
                if isinstance(previous, list)
                else ["Shared cleanup evidence missing"]
            ) + failures
            cleanup["status"] = "failed"
            self.result["cleanup"] = cleanup
            self.result["status"] = "failed"
        if self.selected_case is None and not driver.consumer_published:
            try:
                driver.publish_consumers()
            except (OSError, ValueError, RuntimeError) as error:
                self.errors.append("Consumer evidence publication: " + str(error))
                self.result["status"] = "failed"
