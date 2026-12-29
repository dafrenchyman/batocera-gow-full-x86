"""Own one ordered receiver diagnostic, its failures, receipts and cleanup."""

import os
import subprocess
import time

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import command_line, process_receipt
from batocera_gow.runtime.input.requests import transport_binding
from batocera_gow.runtime.input.stock_details import stock_details
from batocera_gow.runtime.resources import RUNTIME_ROOT

from .contracts import TRANSPORT_CASES, DiagnosticOwner
from .destruction import TransportDestruction
from .evidence import TransportEvidence
from .legacy import LegacyDiagnosticOwner
from .phases import TransportPhases
from .preparation import TransportPreparation
from .sender import StockSender


class TransportDiagnostic:
    """Own exactly one receiver, eight ordered steps and independent root proof."""

    inputs: TransportPreparation
    evidence: TransportEvidence
    destruction: TransportDestruction
    phases: TransportPhases
    sender: StockSender

    def __init__(
        self, service: DiagnosticOwner | LegacyDiagnosticOwner, peer: OwnedProcess
    ) -> None:
        """Prepare only after five-case cleanup, default context and live admission."""
        self.service = service
        self.binding = transport_binding(service.diagnostic_env)
        self.final: dict[str, object] = {}
        self.admission: list[dict[str, object]] = []
        self.compositor = process_receipt(service.compositor)
        self.node_info: os.stat_result | None = None
        self.peer = OwnedProcess(peer.pid)
        self.peer_identity = process_receipt(peer)
        self.source_removed = False
        self.final_removed = False
        self.shortcut_killed = False
        self.terminal = False
        self.terminal_deadline: float | None = None
        self.durable_identity: tuple[int, int, int] | None = None
        self.durable_payload: bytes | None = None
        self.cases: list[dict[str, object]] = []
        self.status = "running"
        self.error: str | None = None
        self.api: subprocess.Popen[bytes] | None = None
        self.api_pin: OwnedProcess | None = None
        self.final_reader: int | None = None
        self.shortcut_reader: int | None = None
        self.shortcut: dict[str, object] = {}
        self.removals: dict[str, object] = {}
        self.preparation: dict[str, object] | None = None
        self.context: list[object]
        self.context_file: dict[str, object] | None
        self._assemble_operations()
        try:
            self.context, self.context_file = self.inputs.prepare()
            self.preparation = self.prepared()
            self.evidence.publish()
        except Exception as error:
            self.status, self.error = "failed", str(error)
            try:
                self.close()
            except Exception as cleanup_error:  # noqa: BLE001 - preserve every teardown failure while re-raising preparation failure.
                self.error += "; cleanup: " + str(cleanup_error)
            finally:
                try:
                    self.evidence.publish()
                finally:
                    self.peer.close()
            raise

    def _assemble_operations(self) -> None:
        """Bind stateless operations to this one transaction owner."""
        self.inputs = TransportPreparation(self)
        self.evidence = TransportEvidence(self)
        self.destruction = TransportDestruction(self)
        self.phases = TransportPhases(self)
        self.sender = StockSender(self)

    def prepared(self) -> dict[str, object]:
        """Return pinned identities, never device descriptors or injection authority."""
        value: dict[str, object] = {
            "phase": "prepared",
            "binding": self.binding,
            "final": self.final,
            "admission": self.admission,
            **self.evidence.observer(),
            "context": self.context,
            "context_file": self.context_file,
            "shortcut": self.shortcut,
        }
        if isinstance(self.service, LegacyDiagnosticOwner):
            value["readers"] = {
                "shortcut": self.shortcut_reader,
                "final": self.final_reader,
                "broker_final": self.service.final.reader,
            }
        return value

    def guard(self) -> None:
        """Revalidate live authority, or leave terminal legacy shutdown to its owner."""
        # Legacy deliberately faults a required app-owned daemon. Its ordinary
        # supervisor, not a surviving diagnostic Worker, now owns shutdown.
        if (
            isinstance(self.service, LegacyDiagnosticOwner)
            and self.status == "terminal-fault"
        ):
            return
        if transport_binding(self.service.diagnostic_env) != self.binding:
            message = "Transport diagnostic binding changed"
            raise PermissionError(message)
        if process_receipt(self.peer) != self.peer_identity or command_line(
            self.peer.pid
        )[:2] != ["/usr/bin/python3", str(RUNTIME_ROOT / "transport_probe.py")]:
            message = "Transport diagnostic receiver changed"
            raise PermissionError(message)
        if process_receipt(self.service.compositor) != self.compositor:
            message = "Transport diagnostic compositor changed"
            raise RuntimeError(message)
        if self.terminal:
            if self.status == "running" and (
                self.terminal_deadline is None
                or time.monotonic() >= self.terminal_deadline
            ):
                message = "Transport terminal completion exceeded receiver deadline"
                raise TimeoutError(message)
            self.service.terminal_check()
            self.destruction.terminal_observation()
        else:
            self.service.check()
            device, admission = self.inputs.final_state()
            if device != self.final or admission != self.admission:
                message = "Transport diagnostic lost SAME final or admission"
                raise RuntimeError(message)
            current_context = (
                self.service.state()["numeric_context"]
                if isinstance(self.service, LegacyDiagnosticOwner)
                else stock_details(
                    self.service.env, self.service.final, self.service.uid
                )["context"]
            )
            if (
                current_context != self.context
                or self.inputs.context_file() != self.context_file
            ):
                message = "Transport stock context changed after prepare"
                raise RuntimeError(message)

    def _finish_case(self, operation: str, record: dict[str, object]) -> None:
        role = (
            "shortcut"
            if operation == "remove-source"
            else "final"
            if operation == "remove-final"
            else None
        )
        if role is not None and role in self.removals:
            record["removal"] = self.removals[role]
        record["end_monotonic_ns"] = time.monotonic_ns()
        self.cases.append(record)
        self.evidence.publish()

    def _admit_phase(self, peer: OwnedProcess, operation: str) -> None:
        self.guard()
        if (peer.pid, peer.start) != (self.peer.pid, self.peer.start):
            message = "Transport phase belongs to another receiver"
            raise PermissionError(message)
        if operation != "abort" and (
            self.status != "running"
            or len(self.cases) >= len(TRANSPORT_CASES)
            or operation != TRANSPORT_CASES[len(self.cases)]
        ):
            message = "Transport diagnostic phase is repeated or out of order"
            raise ValueError(message)

    def perform(self, peer: OwnedProcess, operation: str) -> dict[str, object]:
        """Execute only the next literal step, retaining failure and raw evidence."""
        self._admit_phase(peer, operation)
        if operation == "abort":
            self.status = "aborted"
            self.close()
            self.evidence.publish()
            return {"phase": "aborted", "status": self.status}
        record: dict[str, object] = {
            "name": operation,
            "status": "failed",
            "begin_monotonic_ns": time.monotonic_ns(),
            "final": self.final,
            **self.evidence.observer(),
            "admission": self.admission,
        }
        events: dict[str, list[list[int]]] = {"shortcut": [], "final": []}
        try:
            self.phases.pending(record)
            if operation.startswith("normal-") or operation == "hold-source":
                removed = self.phases.source_chord(operation, events)
            elif operation == "remove-source":
                record["removal"] = self.destruction.remove_source()
                events, removed = self.phases.collect(0.3)
                self.phases.source_reader_removed(record, removed)
            elif operation == "hold-final":
                self.sender.hold_final(record)
                events, removed = self.phases.collect(0.3)
            elif operation == "remove-final":
                record["removal"] = self.destruction.remove_final()
                if isinstance(self.service, LegacyDiagnosticOwner):
                    return self.phases.legacy_terminal_phase(record)
                events, removed = self.phases.collect(0.3)
                self.phases.final_reader_removed(record, removed)
            else:
                events, removed = self.phases.complete_events()
            self.destruction.removal_bounds(operation, record)
            self.phases.phase_state(operation, record, events, removed)
            if operation == "complete":
                self.status = "passed"
                self.close()
        except (
            OSError,
            ValueError,
            RuntimeError,
            subprocess.SubprocessError,
            ExceptionGroup,
        ) as error:
            record.update(status="failed", events=events, error=str(error))
            self.status, self.error = "failed", str(error)
            try:
                self.close()
            except Exception as cleanup_error:  # noqa: BLE001 - retain every cleanup failure alongside the failed phase.
                record["cleanup_error"] = str(cleanup_error)
            raise
        finally:
            self._finish_case(operation, record)
        return {
            "phase": operation,
            "name": operation,
            "status": "passed",
            "record": record,
        }

    def fail(self, error: Exception) -> None:
        """Retain a failed admission/lease/order boundary and attempt all cleanup."""
        self.status, self.error = "failed", str(error)
        try:
            self.close()
        except Exception as cleanup_error:  # noqa: BLE001 - retain every independent cleanup failure in the durable error.
            self.error += "; cleanup: " + str(cleanup_error)
        finally:
            self.evidence.publish()

    def close(self) -> None:
        """Attempt all independently owned teardown even after a failed phase."""
        errors: list[Exception] = []
        for action in (
            self.sender.stop_api,
            self.service.close_diagnostic_pad,
            lambda: self.service.stop_generation(fatal=self.shortcut_killed),
        ):
            try:
                action()
            except Exception as error:  # noqa: BLE001 - attempt every independent owned cleanup and raise all failures together.
                errors.append(error)
        shortcut_child = self.shortcut.get("child")
        removal = self.removals.get("shortcut")
        if (
            isinstance(removal, dict)
            and isinstance(shortcut_child, dict)
            and self.service.last_stop.get("pid") == shortcut_child.get("pid")
        ):
            removal.update(self.service.last_stop)
        for name in ("shortcut_reader", "final_reader"):
            descriptor = getattr(self, name)
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError as error:
                    errors.append(error)
                setattr(self, name, None)
        if self.status == "terminal-fault":
            try:
                self.evidence.publish()
            except Exception as error:  # noqa: BLE001 - retain publication failure alongside owned cleanup.
                errors.append(error)
        if errors:
            message = "Transport diagnostic cleanup failed"
            raise ExceptionGroup(message, errors)
