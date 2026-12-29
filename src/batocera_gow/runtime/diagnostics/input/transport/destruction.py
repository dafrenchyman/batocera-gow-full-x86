"""Observe pinned creator destruction without manufacturing completion."""

import os
import signal
import stat
import time
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.requests import filesystem_identity
from batocera_gow.runtime.input.sources import (
    INPUT_DEVICE_MAJOR,
    EventNode,
    Source,
    node_identity,
)

from .contracts import REMOVAL_NS, REMOVAL_SECONDS
from .legacy import LegacyDiagnosticOwner, LegacyGeneration
from .observations import close_creator_duplicates, creator_descriptors, kernel_paths

if TYPE_CHECKING:
    from batocera_gow.runtime.input.process_pins import OwnedProcess

    from .transaction import TransportTransaction


def wait_shortcut_removal(
    *, pin: "OwnedProcess", name: str, started: float
) -> tuple[float, int]:
    """Observe creator and kernel absence within the original removal budget."""
    while pin.valid() or Path("/sys/devices/virtual/input", name).exists():
        if time.monotonic() - started >= REMOVAL_SECONDS:
            message = "Transport shortcut device did not disappear within2s"
            raise TimeoutError(message)
        time.sleep(0.01)
    disappeared = time.monotonic() - started
    disappeared_ns = time.monotonic_ns()
    return disappeared, disappeared_ns


class TransportDestruction:
    """Borrow one TransportDiagnostic; never copy its mutable lifetime."""

    def __init__(self, diagnostic: "TransportTransaction") -> None:
        """Borrow the diagnostic until its own close and final publication finish."""
        self.diagnostic = diagnostic

    def terminal_observation(self) -> dict[str, object]:
        """Require actual creator, kernel, metadata and consumer FD absence."""
        diagnostic = self.diagnostic
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            message = "Legacy final loss requires terminal shutdown observation"
            raise TypeError(message)
        source = diagnostic.service.final
        if diagnostic.node_info is None or source.node is None:
            message = "Transport terminal final pin is absent"
            raise RuntimeError(message)
        metadata = Path("/run/udev/data") / (
            f"c{os.major(diagnostic.node_info.st_rdev)}:{os.minor(diagnostic.node_info.st_rdev)}"
        )
        fds: list[dict[str, object]] = []
        for entry in Path(f"/proc/{diagnostic.service.compositor.pid}/fd").iterdir():
            try:
                info = entry.stat()
            except FileNotFoundError:
                continue
            if (
                stat.S_ISCHR(info.st_mode)
                and os.major(info.st_rdev) == INPUT_DEVICE_MAJOR
            ):
                fds.append(
                    {"fd": int(entry.name), "node_identity": list(node_identity(info))}
                )
        lines = diagnostic.service.removal_log(source.node.path.name, source.name)
        if "final" in diagnostic.removals:
            removal = diagnostic.removals["final"]
            if isinstance(removal, dict):
                removal.update(input_fds_after=fds, log_lines=lines)
        if (
            source.process.valid()
            or fds
            or os.path.lexists(source.node.path)
            or Path("/sys/devices/virtual/input", source.sysname).exists()
            or os.path.lexists(metadata)
        ):
            message = (
                "Transport final withdrawal retained creator/device/metadata/input FDs"
            )
            raise RuntimeError(message)
        if not lines:
            message = "LabWC named final removal evidence is absent"
            raise RuntimeError(message)
        # This proves final evdev withdrawal, not native parent-seat delivery.
        return {
            "creator_absent": True,
            "sysfs_absent": True,
            "node_absent": True,
            "metadata_absent": True,
            "input_fds": fds,
            "log_lines": lines,
        }

    def remove_source(self) -> dict[str, object]:
        """Destroy the pinned shortcut creator within the original removal bound."""
        diagnostic = self.diagnostic
        active = diagnostic.service.active
        if (
            active is None
            or active.pin is None
            or (
                not isinstance(diagnostic.service, LegacyDiagnosticOwner)
                and active.child is None
            )
            or active.node is None
            or active.kernel_name is None
        ):
            message = "Transport shortcut creator pin is absent"
            raise RuntimeError(message)
        creator = process_receipt(active.pin)
        descriptors = creator_descriptors(active.pin, active.kernel_name)
        paths_before = kernel_paths(
            node=active.node.path,
            name=active.kernel_name,
            devt=active.node.path.stat().st_rdev,
            publication=(
                None
                if isinstance(diagnostic.service, LegacyDiagnosticOwner)
                else diagnostic.service.root / "shortcut-ordinary.json"
            ),
        )
        admission_before = diagnostic.inputs.final_state()[1]
        pin, node, name = active.pin, active.node, active.kernel_name
        devt = active.node.path.stat().st_rdev
        evidence: dict[str, object] = {
            "creator": creator,
            "creator_descriptors_before": descriptors,
            "input_fds_before": admission_before,
            "kernel_before": paths_before,
        }
        diagnostic.removals["shortcut"] = evidence
        started = time.monotonic()
        active.pin.send(signal.SIGKILL)
        evidence["signal"] = int(signal.SIGKILL)
        diagnostic.shortcut_killed = True
        duplicates = close_creator_duplicates(active.kernel_name)
        evidence["creator_duplicates_closed"] = duplicates
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            evidence.update(
                root_wait="not-child",
                root_reaped=False,
                app_wait_required=True,
                worker=diagnostic.compositor,
                admission_observation="prepare-retained",
            )
            # Forget the closed creator number before Source.close can encounter
            # a reused descriptor.
            if isinstance(active, LegacyGeneration):
                active.source.creator = None
        else:
            if active.child is None:
                message = "Transport shortcut child ownership is absent"
                raise RuntimeError(message)
            status = active.child.wait(
                timeout=max(0.01, 2 - (time.monotonic() - started))
            )
            evidence["returncode"] = status
            if status != -signal.SIGKILL:
                message = "Transport shortcut creator was not SIGKILLed"
                raise RuntimeError(message)
        disappeared, disappeared_ns = wait_shortcut_removal(
            pin=active.pin, name=active.kernel_name, started=started
        )
        descriptors_after = creator_descriptors(pin, name)
        evidence.update(
            disappeared_monotonic_ns=disappeared_ns,
            disappearance_seconds=disappeared,
            creator_descriptors_after=descriptors_after,
        )
        if descriptors_after:
            message = "Transport shortcut creator duplicates survived SIGKILL"
            raise RuntimeError(message)
        try:
            diagnostic.service.stop_generation(fatal=True)
        finally:
            evidence.update(diagnostic.service.last_stop)
            evidence["kernel_after"] = kernel_paths(
                node=node.path,
                name=name,
                devt=devt,
                publication=(
                    None
                    if isinstance(diagnostic.service, LegacyDiagnosticOwner)
                    else diagnostic.service.root / "shortcut-ordinary.json"
                ),
            )
            evidence["input_fds_after"] = diagnostic.inputs.final_state()[1]
        return evidence

    def remove_final(self) -> dict[str, object]:
        """Withdraw the original final and retain independent terminal observations."""
        diagnostic = self.diagnostic
        source = diagnostic.service.final
        if diagnostic.service.active is not None or not diagnostic.source_removed:
            message = "Transport final removal requires destroyed shortcut generation"
            raise RuntimeError(message)
        creator = process_receipt(source.process)
        if source.node is None or diagnostic.node_info is None:
            message = "Transport final kernel pin disappeared"
            raise RuntimeError(message)
        descriptors = creator_descriptors(source.process, source.sysname)
        metadata_path = Path("/run/udev/data") / (
            f"c{os.major(diagnostic.node_info.st_rdev)}:{os.minor(diagnostic.node_info.st_rdev)}"
        )
        paths_before = kernel_paths(
            node=source.node.path,
            name=source.sysname,
            devt=diagnostic.node_info.st_rdev,
            publication=metadata_path,
        )
        admission_before = diagnostic.inputs.final_state()[1]
        evidence: dict[str, object] = {
            "creator": creator,
            "creator_descriptors_before": descriptors,
            "input_fds_before": admission_before,
            "kernel_before": paths_before,
            "observation_completed_monotonic_ns": None,
            "observation_attempt_monotonic_ns": None,
        }
        diagnostic.removals["final"] = evidence
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            evidence["metadata_directory"] = filesystem_identity(
                metadata_path.parent.stat()
            )
            evidence["lifecycle"] = "required-daemon-terminal-fault"
            diagnostic.status = "terminal-fault"
            # Publish the exact live pins before the destructive signal. The
            # independent host must join shutdown; this process cannot witness
            # its own eventual absence.
            diagnostic.evidence.publish()
        diagnostic.service.close_diagnostic_pad()
        if not isinstance(diagnostic.service, LegacyDiagnosticOwner):
            diagnostic.service.stock.close()
        diagnostic.terminal = True
        diagnostic.terminal_deadline = time.monotonic() + 3
        started_ns = time.monotonic_ns()
        deadline_ns = started_ns + 2_000_000_000
        diagnostic.destruction.kill_final_creator(
            source=source, evidence=evidence, deadline_ns=deadline_ns
        )
        deadline = deadline_ns / 1_000_000_000
        while (
            source.process.valid()
            or Path("/sys/devices/virtual/input", source.sysname).exists()
        ):
            if time.monotonic() >= deadline:
                message = "Transport final creator/device did not disappear within2s"
                raise TimeoutError(message)
            time.sleep(0.01)
        disappeared_ns = time.monotonic_ns()
        descriptors_after = creator_descriptors(source.process, source.sysname)
        evidence.update(
            disappeared_monotonic_ns=disappeared_ns,
            creator_descriptors_after=descriptors_after,
        )
        if descriptors_after:
            message = "Transport final creator duplicates survived SIGKILL"
            raise RuntimeError(message)
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            evidence.update(
                creator_absent=not source.process.valid(),
                kernel_after=kernel_paths(
                    node=source.node.path,
                    name=source.sysname,
                    devt=diagnostic.node_info.st_rdev,
                    publication=metadata_path,
                ),
                shutdown_observation="pending-independent-host",
            )
            return evidence
        # Do not pre-neutralize. Keep our independent reader for actual ENODEV.
        source.close()
        evidence["kernel_after"] = kernel_paths(
            node=source.node.path,
            name=source.sysname,
            devt=diagnostic.node_info.st_rdev,
            publication=metadata_path,
        )
        diagnostic.destruction.observe_final_removal(
            evidence,
            started_ns=started_ns,
            deadline_ns=deadline_ns,
            metadata_path=metadata_path,
            kernel=(source.node, diagnostic.node_info),
        )
        diagnostic.sender.stop_api()
        return evidence

    def kill_final_creator(
        self, *, source: Source, evidence: dict[str, object], deadline_ns: int
    ) -> None:
        """Signal and settle only the pinned final creator."""
        diagnostic = self.diagnostic
        source.process.send(signal.SIGKILL)
        evidence["signal"] = int(signal.SIGKILL)
        if (
            not isinstance(diagnostic.service, LegacyDiagnosticOwner)
            and diagnostic.service.final_child is None
        ):
            message = "Transport final child ownership is absent"
            raise RuntimeError(message)
        duplicates = close_creator_duplicates(source.sysname)
        evidence["creator_duplicates_closed"] = duplicates
        source.creator = None
        deadline = deadline_ns / 1_000_000_000
        if isinstance(diagnostic.service, LegacyDiagnosticOwner):
            evidence.update(
                root_wait="not-child",
                root_reaped=False,
                worker=diagnostic.compositor,
            )
        else:
            if diagnostic.service.final_child is None:
                message = "Transport final child ownership is absent"
                raise RuntimeError(message)
            status = diagnostic.service.final_child.wait(
                timeout=max(0.01, deadline - time.monotonic())
            )
            evidence["returncode"] = status
            if status != -signal.SIGKILL:
                message = "Transport final creator was not SIGKILLed"
                raise RuntimeError(message)

    def observe_final_removal(
        self,
        evidence: dict[str, object],
        *,
        started_ns: int,
        deadline_ns: int,
        metadata_path: Path,
        kernel: tuple[EventNode, os.stat_result],
    ) -> None:
        """Observe complete withdrawal within the original phase deadline."""
        diagnostic = self.diagnostic
        source = diagnostic.service.final
        node, info = kernel
        deadline = deadline_ns / 1_000_000_000
        while True:
            evidence["observation_attempt_monotonic_ns"] = time.monotonic_ns()
            try:
                observed = diagnostic.destruction.terminal_observation()
            except RuntimeError:
                evidence["observation_attempt_monotonic_ns"] = time.monotonic_ns()
                evidence["disappearance_seconds"] = (
                    time.monotonic_ns() - started_ns
                ) / 1_000_000_000
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.01)
            else:
                evidence.update(
                    input_fds_after=observed["input_fds"],
                    kernel_after=kernel_paths(
                        node=node.path,
                        name=source.sysname,
                        devt=info.st_rdev,
                        publication=metadata_path,
                    ),
                    **observed,
                )
                completed_ns = time.monotonic_ns()
                evidence.update(
                    observation_attempt_monotonic_ns=completed_ns,
                    observation_completed_monotonic_ns=completed_ns,
                    disappearance_seconds=(completed_ns - started_ns) / 1_000_000_000,
                )
                if completed_ns > deadline_ns:
                    message = "Transport complete withdrawal observation exceeded2s"
                    raise TimeoutError(message)
                break

    @staticmethod
    def removal_bounds(operation: str, record: dict[str, object]) -> None:
        """Require disappearance and terminal observation inside the phase bound."""
        removal = record.get("removal")
        if isinstance(removal, dict):
            disappeared_ns = removal.get("disappeared_monotonic_ns")
            began_ns = record["begin_monotonic_ns"]
            if (
                type(disappeared_ns) is not int
                or type(began_ns) is not int
                or not 0 <= disappeared_ns - began_ns <= REMOVAL_NS
            ):
                message = (
                    "Transport creator/device disappearance exceeded phase2s bound"
                )
                raise TimeoutError(message)
            if operation == "remove-final":
                completed_ns = removal.get("observation_completed_monotonic_ns")
                if (
                    type(completed_ns) is not int
                    or not disappeared_ns <= completed_ns <= began_ns + 2_000_000_000
                ):
                    message = (
                        "Transport complete withdrawal observation "
                        "exceeded phase2s bound"
                    )
                    raise TimeoutError(message)
