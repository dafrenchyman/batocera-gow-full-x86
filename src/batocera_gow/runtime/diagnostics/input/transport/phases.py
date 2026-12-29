"""Observe and validate the diagnostic owner's ordered kernel phases."""

import errno
import time
from typing import TYPE_CHECKING

from batocera_gow.runtime.input.devices import read_ioctl_bits
from batocera_gow.runtime.input.events import MAX_PHASE_EVENTS, drain_input_events
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import node_identity

from .contracts import KEY_MENU, KEY_SPACE, TRANSPORT_CASES
from .legacy import LegacyDiagnosticOwner

if TYPE_CHECKING:
    from .transaction import TransportTransaction


class TransportPhases:
    """Borrow one TransportDiagnostic; never copy its mutable lifetime."""

    def __init__(self, diagnostic: "TransportTransaction") -> None:
        """Borrow the diagnostic until its own close and final publication finish."""
        self.diagnostic = diagnostic

    def collect(
        self, duration: float
    ) -> tuple[dict[str, list[list[int]]], dict[str, bool]]:
        """Drain independent readers under the existing liveness and event bounds."""
        diagnostic = self.diagnostic
        events: dict[str, list[list[int]]] = {"shortcut": [], "final": []}
        removed = {
            "shortcut": diagnostic.source_removed,
            "final": diagnostic.final_removed,
        }
        deadline = time.monotonic() + duration
        while True:
            for name, descriptor in (
                ("shortcut", diagnostic.shortcut_reader),
                ("final", diagnostic.final_reader),
            ):
                if descriptor is not None and not removed[name]:
                    rows, gone = drain_input_events(descriptor)
                    events[name].extend(rows)
                    removed[name] = gone
                    if len(events[name]) > MAX_PHASE_EVENTS:
                        message = "Transport phase exceeded kernel event bound"
                        raise RuntimeError(message)
            if time.monotonic() >= deadline:
                break
            if diagnostic.terminal:
                diagnostic.service.terminal_check()
            else:
                diagnostic.service.check()
            time.sleep(0.01)
        return events, removed

    def pending(self, record: dict[str, object]) -> None:
        """Refuse kernel events left between ordered phases."""
        diagnostic = self.diagnostic
        pending, _removed = diagnostic.phases.collect(0)
        record["pending_events"] = pending
        if any(pending.values()):
            message = "Transport diagnostic found inter-phase kernel events"
            raise RuntimeError(message)

    @staticmethod
    def phase_values(operation: str) -> tuple[tuple[int, ...], tuple[int, ...]]:
        """Return exact expected shortcut and final edge values for this phase."""
        shortcut_values = (
            (1, 0)
            if operation.startswith("normal-")
            else (1,)
            if operation == "hold-source"
            else (0,)
            if operation == "remove-source"
            else ()
        )
        final_values = (
            (1, 0)
            if operation.startswith("normal-")
            else (1,)
            if operation in ("hold-source", "hold-final")
            else (0,)
            if operation == "remove-source"
            else ()
        )
        return shortcut_values, final_values

    def phase_state(
        self,
        operation: str,
        record: dict[str, object],
        events: dict[str, list[list[int]]],
        removed: dict[str, bool],
    ) -> None:
        """Validate observed edges and held keys without weakening terminal proof."""
        diagnostic = self.diagnostic
        diagnostic.guard()
        active_keys = {
            name: (
                read_ioctl_bits(descriptor=descriptor, request=0x80604518, size=96)
                if descriptor is not None and not removed[name]
                else []
            )
            for name, descriptor in (
                ("shortcut", diagnostic.shortcut_reader),
                ("final", diagnostic.final_reader),
            )
        }
        if operation == "hold-final" and isinstance(
            diagnostic.service, LegacyDiagnosticOwner
        ):
            helper = diagnostic.service.helper_source
            api = record.get("api")
            if (
                helper is None
                or diagnostic.api_pin is None
                or helper.process is not diagnostic.api_pin
                or not diagnostic.api_pin.valid()
                or helper.node is None
                or helper.reader is None
                or helper.name != "virtual keyboard"
                or not helper.valid()
                or read_ioctl_bits(
                    descriptor=helper.reader, request=0x80604521, size=96
                )
                != [KEY_MENU]
                or read_ioctl_bits(
                    descriptor=helper.reader, request=0x80604518, size=96
                )
                != [KEY_MENU]
                or not isinstance(api, dict)
            ):
                message = "Legacy send helper source/held state differs"
                raise RuntimeError(message)
            # The stock shebang can exec its interpreter after Popen returns.
            # Bind both receipts to the live helper only after source readiness.
            api["process"] = process_receipt(diagnostic.api_pin)
            api["helper_source"] = {
                "sysname": helper.sysname,
                "node": str(helper.node.path),
                "node_identity": list(node_identity(helper.node.path.stat())),
                "devt": helper.devt,
                "creator": process_receipt(helper.process),
            }
        shortcut_values, final_values = diagnostic.phases.phase_values(operation)
        expected_shortcut = [[1, KEY_MENU, value] for value in shortcut_values]
        expected_final = [[1, KEY_SPACE, value] for value in final_values]
        # Evdev can provide the shortcut kernel's cancellation release before ENODEV.
        shortcut_ok = events["shortcut"] == expected_shortcut
        if operation == "remove-source":
            shortcut_ok = events["shortcut"] in ([], [[1, KEY_MENU, 0]])
        final_ok = events["final"] == expected_final
        if operation == "remove-final":
            final_ok = events["final"] in ([], [[1, KEY_SPACE, 0]])
            record["release_origin"] = (
                "kernel-evdev-release-before-disconnect"
                if events["final"]
                else (
                    "consumer-observation-required"
                    if isinstance(diagnostic.service, LegacyDiagnosticOwner)
                    else "compositor-removal-without-final-evdev-release"
                )
            )
        wanted = [KEY_SPACE] if operation in ("hold-source", "hold-final") else []
        shortcut_wanted = [KEY_MENU] if operation == "hold-source" else []
        if (
            not shortcut_ok
            or not final_ok
            or active_keys != {"shortcut": shortcut_wanted, "final": wanted}
        ):
            message = "Transport stock events or exact held state differ"
            raise RuntimeError(message)
        record.update(
            events=events,
            active_keys=active_keys,
            device_removed=removed,
            status="passed",
        )

    def source_reader_removed(
        self, record: dict[str, object], removed: dict[str, bool]
    ) -> None:
        """Retain actual shortcut ENODEV before releasing the held chord."""
        diagnostic = self.diagnostic
        if not removed["shortcut"]:
            message = "Removed shortcut event reader did not report ENODEV"
            raise RuntimeError(message)
        removal = record["removal"]
        if isinstance(removal, dict):
            removal["enodev"] = True
            removal["reader_result"] = {
                "descriptor": diagnostic.shortcut_reader,
                "errno": errno.ENODEV,
                "name": "ENODEV",
            }
            cleanup = removal.get("cleanup")
            if isinstance(cleanup, dict):
                removal.update(cleanup)
        diagnostic.source_removed = True
        diagnostic.removals["shortcut"] = record["removal"]
        diagnostic.sender.chord(pressed=False)

    def final_reader_removed(
        self, record: dict[str, object], removed: dict[str, bool]
    ) -> None:
        """Retain actual final ENODEV independently of creator settlement."""
        diagnostic = self.diagnostic
        if not removed["final"]:
            message = "Removed final event reader did not report ENODEV"
            raise RuntimeError(message)
        removal = record["removal"]
        if isinstance(removal, dict):
            removal["enodev"] = True
            removal["reader_result"] = {
                "descriptor": diagnostic.final_reader,
                "errno": errno.ENODEV,
                "name": "ENODEV",
            }
        diagnostic.final_removed = True
        diagnostic.removals["final"] = record["removal"]

    def complete_events(self) -> tuple[dict[str, list[list[int]]], dict[str, bool]]:
        """Require both destructive phases before collecting completion events."""
        diagnostic = self.diagnostic
        if (
            not diagnostic.source_removed
            or not diagnostic.final_removed
            or len(diagnostic.cases) != len(TRANSPORT_CASES) - 1
        ):
            message = "Transport completion lacks both destructive cases"
            raise RuntimeError(message)
        return diagnostic.phases.collect(0)

    def source_chord(
        self, operation: str, events: dict[str, list[list[int]]]
    ) -> dict[str, bool]:
        """Observe the fixed source chord through the original independent readers."""
        diagnostic = self.diagnostic
        diagnostic.sender.chord(pressed=True)
        rows, removed = diagnostic.phases.collect(0.22)
        events.update(rows)
        if operation.startswith("normal-"):
            diagnostic.sender.chord(pressed=False)
            more, removed = diagnostic.phases.collect(0.22)
            for name, event_rows in events.items():
                event_rows.extend(more[name])
        return removed

    def legacy_terminal_phase(self, record: dict[str, object]) -> dict[str, object]:
        """Retain only actual immediate kernel observations after required failure."""
        diagnostic = self.diagnostic
        events, removed = diagnostic.phases.collect(0)
        if removed["final"]:
            diagnostic.phases.final_reader_removed(record, removed)
        try:
            diagnostic.phases.phase_state("remove-final", record, events, removed)
        except RuntimeError as error:
            record["terminal_observation_error"] = str(error)
        record.update(
            status="terminal-fault",
            lifecycle="required-daemon-terminal-fault",
            events=events,
            device_removed=removed,
        )
        diagnostic.status = "terminal-fault"
        return {
            "phase": "remove-final",
            "name": "remove-final",
            "status": "terminal-fault",
            "record": record,
        }
