"""Finite eight-phase SDL diagnostic orchestration and cleanup."""

import json
import os
import signal
import subprocess
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.transport.contracts import TRANSPORT_CASES
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.resources import publish_bytes
from batocera_gow.runtime.selection import ImageSelection

from . import consumer_focus, consumer_phases, consumer_terminal, control
from .consumer_process import ConsumerProcess
from .evidence import ProbeError, object_record, require
from .probe import Probe


class ConsumerDiagnostic:
    """Own the existing eight-consumer algorithm for either selected topology."""

    def __init__(
        self,
        *,
        owner: Probe,
        mode: ProducerMode | None,
        backend: str,
        selection: ImageSelection,
        finish_input: Callable[[], None] | None = None,
    ) -> None:
        """Share the existing probe's report and independently owned stock sources."""
        require(backend in ("wayland", "x11"), "Unsupported diagnostic backend")
        self.owner = owner
        self.finish_input = finish_input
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
            prepared = control.request(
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
                control.request(
                    {"command": "transport-diagnostic", "operation": "abort"}
                )
                self.diagnostic_finished = True
            except (OSError, RuntimeError, ValueError) as error:
                failures.append(str(error))
        if self.diagnostic_prepared and self.consumer_backend == "wayland":
            self.owner.pad = None
            if self.finish_input is not None:
                self.finish_input()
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
        return consumer_focus.wait_focus(
            self=self,
            row=row,
            backend=backend,
            focused=focused,
            budget_ns=budget_ns,
            before_ns=before_ns,
        )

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
        return consumer_focus.prepare_consumer_focus(
            self=self,
            name=name,
            row=row,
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
        return consumer_terminal.observe_legacy_terminal_release(
            self=self,
            row=row,
            root=root,
            foreground=foreground,
            deadline=deadline,
            timing=timing,
        )

    def legacy_terminal_request(
        self, row: dict[str, object], timing: dict[str, object]
    ) -> dict[str, object] | None:
        """Retain a reply or its loss; only the HOST can qualify independent death."""
        return consumer_terminal.legacy_terminal_request(
            self=self,
            row=row,
            timing=timing,
        )

    def legacy_terminal_phase(self) -> None:
        """Fault the real required daemon; retain release only if actually seen."""
        return consumer_terminal.legacy_terminal_phase(self)

    def consumer_phase(self, name: str) -> None:
        """Compare exact event deltas and SDL held/focus state around root action."""
        return consumer_phases.consumer_phase(self, name)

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


MAX_CONSUMER_BYTES = 262144
