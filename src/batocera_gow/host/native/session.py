"""Serial native session ownership, deadlines and sole foreground finalization."""

import json
import os
import re
import time
import uuid
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from types import TracebackType
from typing import TYPE_CHECKING, Self

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.contracts import SystemClock, Transport
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.delivery.admission import local_evidence_admission
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.delivery.preparation import ImagePreparation
from batocera_gow.host.native.preparation.cases import (
    check_psx_selections,
    require_prepared_cases,
    run_coordinator_case,
)
from batocera_gow.host.native.preparation.contracts import SessionCleanup
from batocera_gow.host.native.preparation.development import (
    stage_development,
    upload_development,
)
from batocera_gow.host.native.preparation.parent_input import run_parent_input
from batocera_gow.host.native.preparation.publication import (
    bound_reports_intact,
    finish_after_error,
    retain_finalization_failure,
    session_context,
    summaries,
)
from batocera_gow.host.native.preparation.resources import (
    allocate_local_namespace,
    inspect_selected_image,
    preparation_case,
    remove_owned_state,
    retain_workflow_output,
    retention_pass,
    settle_prepared_state,
)
from batocera_gow.host.native.preparation.summary import preparation_summary
from batocera_gow.host.native.reports.session_summary import (
    SESSION_SCHEMA,
    aggregate_status,
    session_case_summary,
)
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.execution_context import qualify_host_context
from batocera_gow.host.qualification.parent_checks import ParentInputChecks
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION, resolve_selectors

if TYPE_CHECKING:
    from batocera_gow.host.development.snapshot import DevelopmentSnapshot


class NativeSession:
    """Own one prepared image and independent serial case coordinators."""

    def __init__(  # noqa: PLR0913 - preparation borrows distinct owners.
        self,
        snapshot: BuildSnapshot,
        config: NativeConfig,
        transport: Transport,
        images: LocalImages,
        artifacts: Artifacts,
        *,
        workflow_cleanup: SessionCleanup | None = None,
    ) -> None:
        """Borrow explicit build/transport boundaries and own only session evidence."""
        if snapshot.image != config.image:
            message = "Native configuration differs from verified image"
            raise NativeError(message)
        if (
            getattr(transport, "target_kind", None) != config.target_kind
            or getattr(transport, "target", None) != config.target
            or getattr(transport, "target_identity", None) != config.target_identity
        ):
            message = "Native transport differs from the explicit target boundary"
            raise NativeError(message)
        if config.target_kind == "local":
            # No file is opened here; the privileged helper creates this exclusively.
            prefix = "/tmp/gow-native-"  # noqa: S108
            pattern = re.escape(prefix) + r"[a-f0-9]{32}"
            if (
                config.local_namespace is not None
                or re.fullmatch(pattern, config.host_root) is None
            ):
                message = "A fresh local execution requires a new exact namespace"
                raise NativeError(message)
            namespace: dict[str, object] = {
                "root": config.host_root,
                "run_id": config.host_root.removeprefix(prefix),
                "owner_token": uuid.uuid4().hex + uuid.uuid4().hex,
                "image": config.image,
                "build_id": config.build_id,
                "target_identity": dict(config.target_identity or {}),
                "pin": None,
            }
            config = replace(config, local_namespace=namespace)
        self.snapshot: BuildSnapshot = snapshot
        self.config: NativeConfig = config
        self.transport: Transport = transport
        self.images: LocalImages = images
        self.workflow_cleanup = workflow_cleanup
        self.definitions = (
            resolve_selectors(config.selectors) if config.selectors else ()
        )
        self.applicable = {
            definition.id: definition
            for definition in self.definitions
            if definition.applicable(config.image_selection)
        }
        self.retention_started = False
        self.artifacts: Artifacts = artifacts
        self.parent_input = ParentInputChecks(
            root=snapshot.root,
            image=snapshot.image,
            build_id=snapshot.build_id,
            processes=SystemProcesses(),
            environment=os.environ,
            remote=(
                SSHTransport(
                    transport.config,
                    files("batocera_gow.host.qualification.parent")
                    .joinpath("remote.py")
                    .read_text(encoding="utf-8"),
                )
                if isinstance(transport, SSHTransport)
                else None
            ),
            native=config,
            debug=config.debug,
        )
        self.reports: dict[str, dict[str, object]] = {}
        self.report_evidence: dict[str, object] = {}
        self.preparation: dict[str, object] = {"status": "not-run"}
        self.session_required: bool = True
        self.blocked: str | None = None
        self.retain_reservation: bool = False
        self.prepared: bool = False
        self.running: bool = False
        self.reservation: tuple[Coordinator, NativeCase] | None = None
        self.development: DevelopmentSnapshot | None = None
        self.development_workspace: Path | None = None
        self.development_workspace_pin: list[int] | None = None
        self.emergency_contexts: list[Path] = []
        self.remote_development_started = False
        self.psx_selections: dict[str, dict[str, object]] = {}
        self.final_report: dict[str, object] | None = None
        self.finalization_started = False
        self.invocation_deadline = time.monotonic() + config.budgets.invocation
        self.local_namespace_started = False
        self.local_namespace_removed = False
        self.context = session_context(self)
        self.image_preparation = ImagePreparation(self)

    def coordinator(
        self, *, config: NativeConfig, artifacts: Artifacts, run_id: str
    ) -> Coordinator:
        """Construct a case owner at the session's selected clock/transport boundary."""
        return Coordinator(
            config=config,
            transport=self.transport,
            clock=SystemClock(),
            artifacts=artifacts,
            run_id=run_id,
        )

    def __enter__(self) -> Self:
        """Prepare once and unwind all owned resources if setup cannot yield."""
        try:
            self.prepare()
        except BaseException as error:
            self.preparation["status"] = "failed"
            self.preparation.setdefault(
                "original_failure",
                {
                    "class": type(error).__name__,
                    "message": str(error),
                    "facts": error.facts
                    if isinstance(error, (ImageDeliveryError, StorageAdmissionError))
                    else {},
                },
            )
            try:
                finish_after_error(self, error)
            finally:
                self.context.close()
            raise
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Finalize aggregate evidence and the owned reservation."""
        try:
            if error is None:
                self.finish()
            else:
                finish_after_error(self, error)
        finally:
            self.context.close()

    def prepare(self, *, session_required: bool | None = None) -> None:
        """Prepare image/state alone, or additionally require real session services."""
        if self.finalization_started:
            message = "A finalized foreground session cannot prepare again"
            raise NativeError(message)
        if session_required is None:
            session_required = self.config.session_required
        if session_required and not self.config.session_required:
            message = "Image-only configuration cannot authorize a session"
            raise NativeError(message)
        if self.prepared:
            if session_required and not self.session_required:
                message = "Device-free preparation cannot authorize session execution"
                raise NativeError(message)
            return
        self.session_required = session_required
        expected = inspect_selected_image(self)
        self.context.entered(
            "qualify-host-context",
            stage="preparation",
            case_id=None,
            facts={},
        )
        qualified = qualify_host_context(cwd=Path.cwd(), environment=os.environ)
        self.artifacts.put(
            "host-execution-context.json",
            json.dumps(qualified, sort_keys=True).encode() + b"\n",
        )
        self.context.completed("qualify-host-context", facts=qualified)
        coordinator = self.coordinator(
            config=self.config,
            artifacts=self.artifacts,
            run_id=uuid.uuid4().hex,
        )
        coordinator.invocation_deadline = self.invocation_deadline
        coordinator.context = self.context
        allocate_local_namespace(self, coordinator)
        preflight = coordinator.call(
            "preflight" if session_required else "image_preflight",
            time.monotonic() + self.config.budgets.call,
            prepare_image=True,
            protected=[
                str(Path(self.config.host_root) / "profile-data"),
                *(
                    [self.config.roots.roms, self.config.roots.bios]
                    if self.config.roots is not None
                    else []
                ),
            ],
        )
        coordinator.preflight = preflight
        if session_required:
            coordinator.wolf_id = text(preflight.get("wolf_id"))
            coordinator.discover(time.monotonic() + self.config.budgets.call, None)
        status = coordinator.call(
            "image_status",
            time.monotonic() + self.config.budgets.call,
            image_identity=expected,
        )
        present = self.image_preparation.resident_image_status(status, expected)
        if present and (
            status.get("image") != self.snapshot.image
            or status.get("identity") != expected
        ):
            message = "Remote image identity mismatch"
            raise NativeError(message)
        retain_workflow_output(self)
        self.preparation["local_storage"] = local_evidence_admission(
            self.artifacts.path
        )
        stage_development(self)
        self.preparation["remote_storage"] = (
            self.image_preparation.admit_target_capacity(coordinator, present=present)
        )
        reservation = preparation_case(
            coordinator=coordinator,
            name="image-reservation",
            case_id="native-session-reservation",
        )
        self.reservation = (coordinator, reservation)
        self.artifacts.put(
            "image-reservation-owner-private.json",
            json.dumps(coordinator.base("image_allocate", reservation)).encode("utf-8")
            + b"\n",
        )
        allocated = coordinator.call(
            "image_allocate", time.monotonic() + self.config.budgets.call, reservation
        )
        reservation.pin = record(allocated.get("pin"))
        if present:
            self.preparation |= {
                "status": "passed",
                "image": self.snapshot.image,
                "reused": True,
            }
            upload_development(self, coordinator, reservation)
        else:

            def remove_transfer_state(
                case: NativeCase, *, require_unentered: bool = False
            ) -> None:
                remove_owned_state(
                    self,
                    coordinator=coordinator,
                    case=case,
                    require_unentered=require_unentered,
                )

            self.image_preparation.transfer(
                coordinator=coordinator,
                expected=expected,
                create_transfer=lambda: preparation_case(coordinator, "image-transfer"),
                remove_state=remove_transfer_state,
            )

        self.prepared = True

    def run(self, *selectors: str) -> dict[str, object]:
        """Run a stable selector union through canonical per-case ownership."""
        definitions = resolve_selectors(selectors)
        if (
            self.finalization_started
            or not self.prepared
            or self.running
            or self.blocked
        ):
            raise NativeError(self.blocked or "Native session is not ready")
        require_prepared_cases(self, definitions)
        selected_ids = (*self.reports, *(definition.id for definition in definitions))
        if self.config.budgets.invocation < self.config.minimum_invocation_seconds(
            selected_ids
        ):
            msg = "Foreground invocation limit cannot fit selected serial work"
            raise NativeError(msg)
        if any(definition.id in self.reports for definition in definitions):
            msg = "A foreground session never retries a completed case"
            raise NativeError(msg)
        self.context.state["selectors"] = [
            *(
                sequence(self.context.state.get("selectors", []))
                if self.reports
                else []
            ),
            *selectors,
        ]
        self.context.state["inventory"] = [
            case.record(self.config.image_selection)
            for case in resolve_selectors(
                tuple(text(item) for item in sequence(self.context.state["selectors"]))
            )
        ]
        self.context.commit()
        selected_rows: list[dict[str, object]] = []
        for definition in definitions:
            name = definition.id
            if name in self.reports:
                msg = "A foreground session never retries a completed case"
                raise NativeError(msg)
            if not definition.applicable(self.config.image_selection):
                report: dict[str, object] = {
                    "status": "inapplicable",
                    "cases": [
                        {"case_id": name, "name": name, "status": "inapplicable"}
                    ],
                    "cleanup_complete": True,
                    "evidence_complete": True,
                }
            elif self.blocked:
                report = {
                    "status": "not-run",
                    "cases": [{"case_id": name, "name": name, "status": "not-run"}],
                    # The earlier case owns any unresolved cleanup.
                    "cleanup_complete": True,
                    "evidence_complete": False,
                }
            elif definition.adapter == "parent-input":
                report = run_parent_input(self, name)
            else:
                report = run_coordinator_case(self, definition)
            self.reports[name] = report
            selected_rows.extend(
                record(row) for row in sequence(report.get("cases", []))
            )
            retention_pass(self)
        return {
            **summaries(self, selected_rows),
            "schema": 3,
            "manifest_version": MANIFEST_VERSION,
            "status": aggregate_status(selected_rows),
            "cases": selected_rows,
            "image": self.snapshot.image,
            "build_id": self.snapshot.build_id,
            "cleanup_complete": all(
                report.get("cleanup_complete") is True
                for report in self.reports.values()
            ),
            "evidence_complete": all(
                report.get("evidence_complete") is True
                for report in self.reports.values()
            ),
            "acceptance_complete": aggregate_status(selected_rows) == "passed",
        }

    def finish(self) -> dict[str, object]:
        """Settle reservation and publish the same manifest-based aggregate."""
        if self.final_report is not None:
            return self.final_report
        if self.finalization_started:
            message = "Finalization already attempted; explicit reconciliation required"
            raise NativeError(message)
        self.finalization_started = True
        check_psx_selections(self)
        settle_prepared_state(self)
        rows = [
            record(row)
            for declaration in sequence(self.context.state["inventory"])
            if (identifier := text(record(declaration).get("id"))) in self.reports
            for row in sequence(self.reports[identifier].get("cases", []))
        ]
        cleanup = (
            self.reservation is None
            and not self.retain_reservation
            and all(
                report.get("cleanup_complete") is True
                for report in self.reports.values()
            )
        )
        evidence = (
            bound_reports_intact(self)
            and self.prepared
            and all(
                report.get("evidence_complete") is True
                for report in self.reports.values()
            )
        )
        status = aggregate_status(rows)
        if self.blocked or not cleanup or not evidence:
            status = "failed"
        required = {
            case.id
            for case in resolve_selectors(("all",))
            if case.applicable(self.config.image_selection)
        }
        completed = {
            str(row.get("case_id")) for row in rows if row.get("status") == "passed"
        }
        aggregate: dict[str, object] = {
            **summaries(self, rows),
            "schema": 3,
            "session_schema": SESSION_SCHEMA,
            "manifest_version": MANIFEST_VERSION,
            "image": self.snapshot.image,
            "build_id": self.snapshot.build_id,
            **self.config.image_selection.record(),
            "source": self.config.source,
            "stock_sha256": self.config.stock_sha256,
            "status": status,
            "mode": self.config.execution_mode,
            "debug": self.config.debug,
            "development_snapshot": self.config.development_snapshot,
            "packaged_acceptance": (
                self.config.execution_mode == "packaged" and status == "passed"
            ),
            "preparation": preparation_summary(self.preparation),
            "cases": [session_case_summary(row) for row in rows],
            "report_evidence": self.report_evidence,
            "cleanup_complete": cleanup,
            "evidence_complete": evidence,
            "acceptance_complete": status == "passed",
            "full_regression_gate": (
                status == "passed"
                and completed == required
                and self.config.execution_mode == "packaged"
            ),
            "session_error": self.blocked,
        }
        try:
            self.artifacts.put(
                "image-preparation-private.json",
                json.dumps(self.preparation, sort_keys=True).encode() + b"\n",
            )
            self.artifacts.put(
                "session-report.json",
                json.dumps(aggregate, sort_keys=True).encode() + b"\n",
            )
            self.context.settled(
                status,
                cleanup_complete=cleanup,
                keep_foreground=self.retention_started,
            )
        except (NativeError, OSError, ValueError, TypeError) as error:
            self.context.state["status"] = "running"
            self.context.state.pop("ended_utc", None)
            retain_finalization_failure(self, error)
            raise
        self.final_report = aggregate
        if self.retention_started:
            try:
                retention_pass(self)
            finally:
                self.context.close()
        return aggregate
