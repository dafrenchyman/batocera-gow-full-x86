"""Owned emulator xenia run operations."""

import json
import os
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import MAX_FIRST_USE_BYTES
from batocera_gow.runtime.diagnostics.emulators.lifecycle.clock import Clock
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import ExitBudgets
from batocera_gow.runtime.diagnostics.emulators.lifecycle.operations import (
    runtime_operations,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.xenia import observer as xenia
from batocera_gow.runtime.diagnostics.emulators.xenia.first_use import (
    XeniaFirstUseCommand,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import require
from batocera_gow.runtime.diagnostics.system.winebus.commands import checked_readiness
from batocera_gow.runtime.emulators.xenia import process as xenia_process

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class XeniaRun:
    """Borrow the probe lifetime for xenia run operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def xenia_first_use(self) -> None:
        """Run the owned helper with early bounded readers inside its ten seconds."""
        argv = [self.probe.stock.wine, str(xenia.FIRST_USE)]
        environment = xenia.observer_environment(self.probe.pinned_emulator().pid)
        started = time.monotonic()
        deadline = started + 10
        operation: dict[str, object] = {
            "requested_argv": argv,
            "timeout_seconds": 10,
            "started_monotonic": started,
            "deadline_monotonic": deadline,
            "status": "attempted",
            "process_coverage": "not-observed",
        }
        self.probe.result["first_use_operation"] = operation
        command = XeniaFirstUseCommand(
            argv=argv,
            environment=environment,
            directory=self.probe.directory,
            operation=operation,
        )
        child, payload = command.run(deadline)
        require(
            len(payload) <= MAX_FIRST_USE_BYTES,
            "Xenia first-use response exceeds bound",
        )
        observation = record(json.loads(payload))
        self.probe.result["first_use"] = observation
        require(
            child.returncode == 0
            and observation
            == {
                "schema": 1,
                "event": "first_use",
                "status": "passed",
                "action": "decline-quickstart-browser",
                "guest_input": False,
            },
            "Exact owned Xenia first-use disclaimer was not declined",
        )

    def run_xenia(self, arguments: Sequence[str]) -> None:
        """Require fresh and independently cold launches in this same owned prefix."""
        require(
            not xenia_process.PREFIX.exists(),
            "Xenia native fixture must begin with no prefix",
        )
        prefix_identity: tuple[int, int] | None = None
        self.probe.result["xenia_sessions"] = self.probe.xenia_sessions
        for phase in ("fresh", "cold"):
            preparation_started = time.monotonic()
            self.probe.xenia_phase = phase
            self.probe.launcher_runtime.launch(arguments)
            lifecycle = EmulatorLifecycle(
                runtime=runtime_operations(self.probe),
                clock=Clock(),
                budgets=ExitBudgets(preparation=60),
                preparation_started=preparation_started,
            )
            try:
                self.probe.result["transition"] = lifecycle.run()
            finally:
                self.probe.result["xenia_startup_timing"] = lifecycle.startup_timing
            self.probe.result["stock_completion"] = (
                self.probe.chords.stock_completion_receipt()
            )
            info = xenia_process.PREFIX.stat()
            current_identity = (info.st_dev, info.st_ino)
            if prefix_identity is None:
                prefix_identity = current_identity
            require(
                current_identity == prefix_identity, "Xenia prefix identity changed"
            )
            display = record(
                record(self.probe.result["transition"])["stock_launch_display"]
            )
            del display["exact_core_loaded"]
            display["exact_backend_loaded"] = True
            environment = {**os.environ, "WINEPREFIX": str(xenia_process.PREFIX)}
            server = subprocess.run(  # noqa: S603 - packaged stock Wine sibling, exact invocation-owned prefix, wait only.
                [str(Path(self.probe.stock.wine).with_name("wineserver")), "-w"],
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
            require(
                server.returncode == 0 and not xenia_process.prefix_processes(),
                "Xenia cold boundary has live prefix processes",
            )
            self.probe.publication.retain_launcher_output()
            self.probe.xenia_sessions.append(
                {
                    "phase": phase,
                    "prefix_identity": list(current_identity),
                    "cold_after_exit": True,
                    "prefix_readiness": {
                        "before_launch": "absent" if phase == "fresh" else "ready",
                        "warm": record(self.probe.result["warm_readiness"])["status"],
                        "cold_after_exit": True,
                    },
                    **{
                        key: self.probe.result[key]
                        for key in (
                            "transition",
                            "stock_completion",
                            "windows_observer",
                            "gpu_libraries",
                            "guest_response",
                            "native_device_consumption",
                            "termination_observation",
                            "chord",
                            *(
                                (
                                    "legacy_default_context",
                                    "legacy_stock_completion",
                                    "backend_identity",
                                )
                                if self.probe.stock.legacy
                                else ()
                            ),
                        )
                    },
                }
            )
            if phase == "fresh":
                readiness = checked_readiness(
                    prefix=xenia_process.PREFIX,
                    wine=Path(self.probe.stock.wine),
                    environment=os.environ,
                    directory=self.probe.directory,
                    label="settled-cold",
                )
                require(
                    readiness == "ready",
                    "Cold initialized Xenia prefix not ready",
                )
                subprocess.run(  # noqa: S603 - same immutable stock server and owned-prefix wait, never termination.
                    [str(Path(self.probe.stock.wine).with_name("wineserver")), "-w"],
                    env=environment,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=30,
                    check=True,
                )
                require(
                    not xenia_process.prefix_processes(),
                    "Readiness left live prefix processes",
                )
                failures: list[str] = []
                self.probe.cleanup.close_process_observers(failures)
                require(not failures, "Xenia first-session observer cleanup failed")
                if self.probe.desktop is not None:
                    self.probe.desktop.close()
                    self.probe.desktop = None
                if self.probe.native_compositor is not None:
                    self.probe.native_compositor.close()
                    self.probe.native_compositor = None
                self.probe.emulator_identity = self.probe.emulator_pinned_at = None
                self.probe.emulator_termination = None
                self.probe.termination_observed = False
                self.probe.launcher_output = self.probe.original_x11_window = None
                self.probe.result.pop("chord", None)
        self.probe.result["xenia_sessions"] = self.probe.xenia_sessions
        self.probe.result["captures"] = list(self.probe.captures.values())
        require(
            self.probe.control == "none",
            "Negative control unexpectedly reached a passing transition",
        )
        self.probe.result["status"] = "passed"
