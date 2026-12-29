"""Owned emulator publication operations."""

import base64
import os
import time
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    ASSERTIONS,
    MAX_METADATA_BYTES,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.actor import clock_record
from batocera_gow.runtime.diagnostics.input.receiver.evidence import require
from batocera_gow.runtime.input.process_pins import live, process_stat
from batocera_gow.runtime.resources import publish_json

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Publication:
    """Borrow the probe lifetime for publication operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def retain_boundary(self, name: str) -> None:
        """Publish one private incomplete observation before final-report cleanup.

        Fixed exclusive names bound retention even if native code exits without
        unwinding Python. These snapshots cannot satisfy the final assertion.
        """
        if name not in (
            "before-chord",
            "chord-pressed",
            "chord-released",
            "launcher-exit",
            "failure",
            "cleanup-start",
            "cleanup-returned",
        ):
            message = "Unknown emulator evidence boundary"
            raise ValueError(message)
        previous = self.probe.boundary
        if name in ("failure", "cleanup-start") and self.probe.launcher is not None:
            self.probe.observation.observe_launch_failure(
                self.probe.active_launcher().poll()
            )
            self.probe.observation.observe_startup_failure()
        self.probe.boundary = name
        value: dict[str, object] = {
            "schema": 1,
            "status": "incomplete",
            "boundary": name,
            "case": self.probe.case.identifier,
            "system": self.probe.case.system,
            "backend": self.probe.case.backend,
            "core": self.probe.case.core,
            "assertions": ASSERTIONS,
            "previous_boundary": previous,
            "observed": time.monotonic(),
            "clock": clock_record(),
            "probe": {"pid": os.getpid(), "start": process_stat(os.getpid())[1]},
            "launcher": (
                {
                    "pid": self.probe.active_launcher().pid,
                    "start": self.probe.launcher_start,
                    "code": self.probe.active_launcher().poll(),
                }
                if self.probe.launcher is not None
                else None
            ),
            "emulator": (
                {
                    "pid": self.probe.pinned_emulator().pid,
                    "start": self.probe.pinned_emulator().start,
                    "live": (
                        live(self.probe.emulator_descriptor())
                        if self.probe.emulator_fd is not None
                        else None
                    ),
                }
                if self.probe.emulator_identity is not None
                else None
            ),
            "private_output": (
                self.probe.launcher_output.observation()
                if self.probe.launcher_output is not None
                else None
            ),
            "observations": {
                key: self.probe.result[key]
                for key in (
                    "media",
                    "profile",
                    "backend_identity",
                    "native_device_consumption",
                    "chord",
                    "termination_observation",
                    "launch_failure_diagnostic",
                    "startup_failure_diagnostic",
                    "xenia_candidate_observations",
                    "xenia_startup_timing",
                    "first_use",
                    "first_use_operation",
                    "readiness_observation",
                    "legacy_mapper_before_chord",
                    "legacy_reset_helper",
                    "failure_observation",
                    "original_failure",
                    "cleanup",
                )
                if key in self.probe.result
            },
            "captures": list(self.probe.captures.values()),
        }
        artifact = "emulator-" + name
        if self.probe.case.backend == "xenia-canary":
            artifact = "xenia-" + self.probe.xenia_phase + "-" + artifact
        publish_json(self.probe.directory / (artifact + ".json"), value)

    def retain_launcher_output(self, *, settled: bool = False) -> None:
        """Keep immutable pre-teardown bytes separate from final reader settlement."""
        if self.probe.case.backend == "xenia-canary":
            name = "xenia-" + self.probe.xenia_phase + "-launcher-private.json"
        elif (
            self.probe.case.system == "mrboom"
            and self.probe.result["status"] == "failed"
            and self.probe.control != "launcher-error"
        ):
            name = "mrboom-launcher-private.json"
        else:
            name = "launcher-output-private.json"
        if settled:
            name = (
                "xenia-" + self.probe.xenia_phase + "-launcher-settled-private.json"
                if self.probe.case.backend == "xenia-canary"
                else "launcher-output-settled-private.json"
            )
        destination = self.probe.directory / name
        if self.probe.launcher_output is not None and not destination.exists():
            if settled:
                self.probe.launcher_output.read_complete(timeout=0.25)
            retained, state = self.probe.launcher_output.snapshot_original()
            publish_json(
                destination,
                {
                    "schema": 1,
                    "output_state": state,
                    "settlement_observation": settled,
                    "exit_observed": self.probe.launcher is not None
                    and self.probe.launcher.poll() is not None,
                    "stdout_eof": state["eof"],
                    "stderr_eof": state["eof"],
                    "stderr_merged": True,
                    "launcher": {
                        "pid": self.probe.launcher.pid
                        if self.probe.launcher is not None
                        else None,
                        "start": self.probe.launcher_start,
                        "returncode": self.probe.launcher.poll()
                        if self.probe.launcher is not None
                        else None,
                    },
                    "bytes": len(retained),
                    "truncated": state["truncated"] is True
                    or len(retained) > MAX_METADATA_BYTES,
                    "stdout_base64": base64.b64encode(
                        retained[:MAX_METADATA_BYTES]
                    ).decode("ascii"),
                },
            )
            if settled:
                self.probe.result["launcher_output_settlement"] = {
                    "exit_observed": self.probe.launcher is not None
                    and self.probe.launcher.poll() is not None,
                    "stdout_eof": state["eof"],
                    "stderr_eof": state["eof"],
                    "private_output": state,
                }
                require(
                    state["eof"] is True and state["read_failed"] is False,
                    "Required stock launcher output did not reach EOF",
                )
