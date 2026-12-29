"""Owned emulator observation operations."""

import contextlib
import select
import signal
import time
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import Observation
from batocera_gow.runtime.diagnostics.emulators.lifecycle.termination import (
    stock_termination,
)
from batocera_gow.runtime.diagnostics.emulators.pixels import rendered_content
from batocera_gow.runtime.diagnostics.emulators.process_metadata import (
    process_leader_stat,
)
from batocera_gow.runtime.diagnostics.emulators.records import optional_record, record
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.emulators.startup.duckstation import (
    duckstation_startup_failure,
)
from batocera_gow.runtime.diagnostics.emulators.startup.stock import (
    launch_exception_observation,
    stock_launch_failure,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.input.receiver.polling import wait_for
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.input.process_pins import OwnedProcess, live, process_stat
from batocera_gow.runtime.input.processes import command_line, process_receipt
from batocera_gow.runtime.input.shortcut.client import request as native_request

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class ProbeObservation:
    """Borrow the probe lifetime for observation operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def observe_production_emulator(self) -> None:
        """Require ordinary lifecycle tick to have independently selected this actor."""
        process = OwnedProcess(self.probe.pinned_emulator().pid)
        try:
            expected = {
                **process_receipt(process),
                "argv": command_line(process.pid),
            }

            def discovered() -> bool:
                self.probe.permission()
                require(process.valid(), "Emulator died before production discovery")
                state = native_request({"command": "stock-state"})
                require(
                    state.get("pin_refusal") is None,
                    "Production stock lifecycle refused emulator discovery",
                )
                observed = state.get("emulator")
                if observed is None:
                    return False
                require(
                    observed == expected,
                    "Production lifecycle discovered a different emulator",
                )
                return True

            wait_for("ordinary production emulator discovery", discovered, 3)
            consumption = record(self.probe.result["native_device_consumption"])
            consumption["production_discovery"] = {
                "status": "passed",
                "diagnostic_registration": False,
                "emulator": expected,
            }
        finally:
            process.close()

    def observe_launch_failure(self, launcher_code: int | None) -> None:
        """Snapshot optional pre-chord diagnostics once, before reader cleanup.

        No emulator identity is needed. Unavailable or unrecognized logs cannot
        change acceptance, and later observations cannot replace this snapshot
        after the existing private reader clears its bytes.
        """
        if (
            launcher_code is None
            or "chord" in self.probe.result
            or "launch_failure_diagnostic" in self.probe.result
            or self.probe.launcher_output is None
        ):
            return
        output = self.probe.launcher_output.read_complete(timeout=0.25)
        self.probe.result["launch_failure_diagnostic"] = {
            "launcher_code": launcher_code,
            "private_output": self.probe.launcher_output.observation(),
            "exception_observation": (
                stock_launch_failure(output)
                if output is not None
                else launch_exception_observation("stream-unavailable")
            ),
        }

    def observe_startup_failure(self) -> None:
        """Freeze DuckStation's optional pre-chord diagnostic after known failure.

        A dead pinned pidfd or a completed owned launcher permits one 250 ms
        settle through the existing reader. Ordinary live startup never waits.
        Completed launchers share the existing exception diagnostic's settle.
        Snapshot bytes are reduced and discarded even without EOF; subsequent
        output and reader cleanup cannot replace this observation.
        """
        if (
            self.probe.case.backend != "duckstation"
            or "chord" in self.probe.result
            or "startup_failure_diagnostic" in self.probe.result
            or self.probe.launcher is None
            or self.probe.launcher_output is None
        ):
            return
        # These optional probes cannot turn unavailable metadata into death or
        # mask an error from the actual lifecycle's process/identity checks.
        launcher_code = None
        with contextlib.suppress(OSError):
            launcher_code = self.probe.active_launcher().poll()
        if launcher_code is None:
            if self.probe.emulator_identity is None or self.probe.emulator_fd is None:
                return
            try:
                if not select.select([self.probe.emulator_fd], [], [], 0)[0]:
                    return
            except (OSError, ValueError):
                return
        try:
            if launcher_code is None:
                self.probe.launcher_output.read_complete(timeout=0.25)
            else:
                self.observe_launch_failure(launcher_code)
        finally:
            output, state = self.probe.launcher_output.snapshot_available()
            self.probe.result["startup_failure_diagnostic"] = {
                "launcher_code": launcher_code,
                "private_output": state,
                "log_observation": duckstation_startup_failure(output),
            }

    def observe_termination(
        self, launcher_code: int | None, *, supervision: dict[str, object] | None = None
    ) -> None:
        """Freeze the first original exits before reading optional console output."""
        if (
            self.probe.termination_observed
            or launcher_code is None
            or self.probe.emulator_identity is None
            or live(self.probe.emulator_descriptor())
        ):
            return
        if self.probe.launcher_output is None:
            message = "Private launcher output missing"
            raise ProbeError(message)
        self.probe.termination_observed = True
        termination: dict[str, object] = {
            "mechanism": "pidfd-and-stock-launcher",
            "launcher": {
                "pid": self.probe.active_launcher().pid,
                "start": self.probe.launcher_start,
                "code": launcher_code,
            },
            "emulator": {
                "pid": self.probe.pinned_emulator().pid,
                "start": self.probe.pinned_emulator().start,
                "live": False,
            },
            "launcher_source": self.probe.stock.launcher_source,
        }
        if supervision is not None:
            termination.update(
                observed_monotonic=time.monotonic(),
                source_log_supervision=supervision,
            )
            self.probe.result["termination_observation"] = termination
        output = self.probe.launcher_output.read_complete(timeout=0.25)
        classification: dict[str, object] = {
            "status": "stream-unavailable",
            "reason": None,
        }
        if output is not None:
            decision = stock_termination(
                output,
                selection=self.probe.stock.selection,
                legacy_final_event=(
                    Path(self.probe.final_identity[3]).name
                    if self.probe.stock.legacy and self.probe.final_identity is not None
                    else None
                ),
            )
            self.probe.emulator_termination = decision.kind
            classification = {
                "status": "classified" if decision.kind is not None else "rejected",
                "reason": decision.reason,
            }
            if decision.warnings:
                classification["warnings"] = list(decision.warnings)
            if decision.logging_error is not None:
                classification["logging_error"] = asdict(decision.logging_error)
        termination.update(
            kind=self.probe.emulator_termination or "unavailable",
            classification=classification,
            private_output=self.probe.launcher_output.observation(),
            complete=self.probe.emulator_termination is not None,
        )
        self.probe.result["termination_observation"] = termination
        self.probe.publication.retain_boundary("launcher-exit")

    def observe_pinned_lifetime(self, pinned: ProcessIdentity) -> bool:
        """Keep pidfd and start identity authoritative through main-thread exit."""
        try:
            try:
                start = process_stat(pinned.pid)[1]
            except ProcessLookupError:
                chord = record(self.probe.result.get("chord", {}))
                if (
                    chord.get("pressed") is not True
                    or chord.get("released") is not True
                    or not live(self.probe.emulator_descriptor())
                ):
                    raise
                # A completed chord can end the main thread before workers.
                # Only Z metadata for this same pinned identity may wait on a
                # still-live thread-group pidfd.
                state, start = process_leader_stat(pinned.pid)
                if state != "Z":
                    raise
            require(
                start == pinned.start,
                "Pinned emulator start identity changed",
            )
            alive = live(self.probe.emulator_descriptor())
        except (FileNotFoundError, ProcessLookupError) as error:
            # Missing metadata proves death only for an ended pinned pidfd.
            # A live thread group still fails closed.
            if not live(self.probe.emulator_descriptor()):
                alive = False
            else:
                self.probe.processes.record_process_failure(
                    "emulator", pinned.pid, pinned.start, self.probe.emulator_fd, error
                )
                raise
        except (OSError, ProbeError) as error:
            self.probe.processes.record_process_failure(
                "emulator", pinned.pid, pinned.start, self.probe.emulator_fd, error
            )
            raise
        return alive

    def launch_rendered_content(self) -> bool:
        """Sample pixels only when an existing checkpoint does not supply proof."""
        checkpoint = (
            "xenia-cold-emulator-before-exit"
            if self.probe.case.backend == "xenia-canary"
            and self.probe.xenia_phase == "cold"
            else "emulator-before-exit"
        )
        if checkpoint in self.probe.captures:
            return True
        candidate = self.probe.directory / "render-sample.png"
        self.probe.capture.capture_image(candidate)
        try:
            return rendered_content(candidate)
        finally:
            candidate.unlink()

    def first_use_at_owned_window(
        self, pinned: ProcessIdentity, active: int | None
    ) -> None:
        """Join the guest's initialized Wine connection before opening a client."""
        if (
            self.probe.case.backend == "xenia-canary"
            and self.probe.xenia_phase == "fresh"
            and active == pinned.pid
            and "first_use_operation" not in self.probe.result
        ):
            # A pinned Wine preloader can precede server initialization. An
            # owned X11 window (including the disclaimer itself) proves the
            # guest has connected before the helper opens its own Wine client.
            self.probe.xenia_run.xenia_first_use()

    def observe_launch_output(
        self, pinned: ProcessIdentity, active: int | None, *, ready: bool
    ) -> tuple[bool, bool, int | None]:
        """Require backend, native-device and window evidence before pixel proof."""
        self.first_use_at_owned_window(pinned, active)
        content = False
        if self.probe.case.backend == "libretro":
            core_loaded = any(
                line.rstrip().endswith(" " + str(self.probe.core_path))
                for line in Path(f"/proc/{pinned.pid}/maps")
                .read_text(encoding="utf-8")
                .splitlines()
            )
        else:
            core_loaded = self.probe.display.standalone_output()
            if self.probe.case.backend == "duckstation":
                core_loaded = (
                    self.probe.duckstation_logs.duckstation_renderer() and core_loaded
                )
        if (
            core_loaded
            and active == pinned.pid
            and ready
            and self.probe.input_route.native_consumption()
        ):
            content = self.launch_rendered_content()
        if (
            self.probe.control == "early-native-exit"
            and content
            and "chord" not in self.probe.result
        ):
            # Native shortcut input deliberately precedes the no-exit barrier.
            # It is a failing control, not guest self-exit qualification.
            self.probe.chords.guide_start()
            self.probe.result["intentional_fault"] = {
                "control": self.probe.control,
                "boundary": "before-no-exit-barrier",
                "applied": True,
                "pid": pinned.pid,
                "start": pinned.start,
            }
        if self.probe.control == "pre-chord-death" and core_loaded:
            self.probe.forced = True
            signal.pidfd_send_signal(self.probe.emulator_descriptor(), signal.SIGTERM)
            self.probe.result["intentional_fault"] = {
                "control": self.probe.control,
                "boundary": "before-chord",
                "applied": True,
                "pid": pinned.pid,
                "start": pinned.start,
            }
        if self.probe.control == "withhold-readiness":
            if content and active == pinned.pid and ready and core_loaded:
                self.probe.result["intentional_fault"] = {
                    "control": self.probe.control,
                    "boundary": "readiness",
                    "applied": True,
                    "actual_content": True,
                    "actual_active": pinned.pid,
                    "pid": pinned.pid,
                    "start": pinned.start,
                }
            content = False
        if self.probe.control == "wrong-window":
            if content and active == pinned.pid and ready and core_loaded:
                self.probe.result["intentional_fault"] = {
                    "control": self.probe.control,
                    "boundary": "active-window",
                    "applied": True,
                    "actual_content": True,
                    "actual_active": pinned.pid,
                    "pid": pinned.pid,
                    "start": pinned.start,
                }
            active = None
        return core_loaded, content, active

    def launcher_code(self, supervision: dict[str, object] | None) -> int | None:
        """Read the unmodified stock status independently of descendant settlement."""
        if supervision is None:
            return self.probe.active_launcher().poll()
        code = record(supervision["launcher"]).get("code")
        launcher_code = code if type(code) is int else None
        if supervision["status"] in ("lost", "malformed") and launcher_code is None:
            message = "DuckStation stock launch supervisor evidence lost"
            raise ProbeError(message)
        return launcher_code

    def observe(self) -> Observation:
        """Sample pinned process, native consumption and render assertions."""
        supervision = (
            self.probe.launcher_runtime.observe_source_log_launcher()
            if isinstance(self.probe.launcher, SourceLogLauncher)
            else None
        )
        self.probe.processes.pin_emulator()
        pinned = self.probe.emulator_identity
        alive = self.probe.emulator_fd is not None and live(
            self.probe.emulator_descriptor()
        )
        launcher_code = self.launcher_code(supervision)
        self.observe_launch_failure(launcher_code)
        self.observe_startup_failure()
        self.observe_termination(launcher_code, supervision=supervision)
        observing_launch = "chord" not in self.probe.result
        active = (
            self.probe.desktop.active_pid()
            if observing_launch and self.probe.desktop is not None
            else None
        )
        core_loaded = False
        content = False
        transport = self.probe.input_route.input_status()
        ready = transport is not None
        if self.probe.final_fd is not None:
            self.probe.input_route.pin_final(transport)
        if alive:
            pinned = self.probe.pinned_emulator()
            alive = self.observe_pinned_lifetime(pinned)
            if (
                alive
                and observing_launch
                and self.probe.case.backend == "libretro"
                and (not self.probe.stock.legacy or self.probe.case.system == "mrboom")
            ):
                active = self.probe.display.native_display(pinned)
            elif (
                alive
                and not self.probe.stock.legacy
                and self.probe.case.backend == "duckstation"
            ):
                active = self.probe.display.duckstation_display(pinned)
            elif (
                alive
                and not self.probe.stock.legacy
                and self.probe.case.backend == "xemu"
                and observing_launch
            ):
                active = self.probe.display.xemu_display(pinned)
        # Standalone render/config/device state may disappear before process exit.
        if alive and pinned is not None and observing_launch:
            core_loaded, content, active = self.observe_launch_output(
                pinned, active, ready=ready
            )
        observation = Observation(
            pinned,
            bool(alive),
            launcher_code,
            active,
            core_loaded,
            content,
            ready,
            self.probe.forced,
            emulator_termination=self.probe.emulator_termination,
            emulator_pinned_at=self.probe.emulator_pinned_at,
            backend_display=(
                optional_record(self.probe.result.get("backend_display"))
                if observing_launch
                and (
                    self.probe.case.backend != "libretro"
                    or not self.probe.stock.legacy
                    or self.probe.case.system == "mrboom"
                )
                else None
            ),
        )
        self.probe.result["readiness_observation"] = {
            "observed_monotonic": time.monotonic(),
            **asdict(observation),
        }
        return observation
