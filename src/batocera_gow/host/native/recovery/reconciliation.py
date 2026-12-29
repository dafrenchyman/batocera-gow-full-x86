"""One saved-resource reconciliation lifetime and its evidence ownership."""

import json
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.contracts import SystemClock, Transport
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.recovery.namespace import (
    inspect_local_namespace,
    remove_local_namespace,
)
from batocera_gow.host.native.recovery.origins import saved_configuration
from batocera_gow.host.native.recovery.records import (
    RECONCILIATION_CHECKPOINT,
    RECONCILIATION_MEMBERS,
    RECONCILIATION_OWNER,
    RECONCILIATION_REPORT,
    RECONCILIATION_SCHEMA,
    RECONCILIATION_SETTLEMENT,
    original_context_binding,
    original_contexts,
    reconciliation_location,
)
from batocera_gow.host.native.recovery.resources import (
    parent_resource,
    reconcile_case,
    resource_case,
    resource_preflight,
    resource_status,
)
from batocera_gow.host.native.recovery.workspace import workspace_resource
from batocera_gow.host.native.reports.retained import RetainedEvidence
from batocera_gow.host.native_request import RecoveryDeadline


@contextmanager
def recovery_evidence(
    root: Path,
    *,
    operation: str,
    fallback: Path,
    failures: list[dict[str, object]],
    parent: Artifacts | RetainedEvidence | None = None,
) -> Iterator[Artifacts | RetainedEvidence]:
    """Storage failure cannot suppress explicitly authorized owned cleanup."""
    if isinstance(parent, RetainedEvidence):
        yield parent
        return
    try:
        owner = Artifacts(root=root, run_id=uuid.uuid4().hex, parent=parent)
    except (NativeError, OSError, ValueError) as error:
        if operation != "cleanup":
            raise
        failures.append(failure_record("open-reconciliation-evidence", error))
        yield RetainedEvidence(fallback)
    else:
        try:
            yield owner
        finally:
            owner.close()


@dataclass(frozen=True)
class Recovery:
    """Keep one operation's authority and publication failures together."""

    directory: Path
    operation: str
    transport: Transport
    parent_transport: Transport | None
    boundary: dict[str, object]
    namespace: dict[str, object] | None
    deadline: RecoveryDeadline | None
    publication_failures: list[dict[str, object]] = field(default_factory=list)

    def publish_owner(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
    ) -> None:
        """Pin this distinct operation before it can be used as settlement proof."""
        if not isinstance(artifacts, Artifacts):
            return
        try:
            artifacts.claim_foreground()
            location = reconciliation_location(
                artifacts.path, expected_pin=identity(artifacts.pin)
            )
            owner = {
                "schema": RECONCILIATION_SCHEMA,
                "operation": self.operation,
                "original_run": str(self.directory),
                "host_root": contexts[0][1]["host_root"],
                "boundary": self.boundary,
                "context_bindings": [
                    original_context_binding(path, context)
                    for path, context in contexts
                ],
                **location,
            }
            artifacts.put(
                RECONCILIATION_OWNER,
                json.dumps(owner, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError, TypeError) as error:
            self.publication_failures.append(
                failure_record("publish-reconciliation-owner", error)
            )

    @staticmethod
    def publish_settlement(
        artifacts: Artifacts | RetainedEvidence, result: dict[str, object]
    ) -> None:
        """Bind the exact published owner, resource checkpoint and final report."""
        if not isinstance(artifacts, Artifacts) or result.get("status") != "completed":
            return
        try:
            settlement = {
                "schema": RECONCILIATION_SCHEMA,
                "members": {
                    name: artifacts.published_binding(name)["pin"]
                    for name in RECONCILIATION_MEMBERS
                },
            }
            artifacts.put(
                RECONCILIATION_SETTLEMENT,
                json.dumps(settlement, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            result.update(
                status="incomplete",
                publication_failure=failure_record(
                    "publish-reconciliation-settlement", error
                ),
            )

    def _parents(
        self,
        path: Path,
        context: dict[str, object],
        artifacts: Artifacts | RetainedEvidence,
    ) -> Iterator[dict[str, object]]:
        for value in sequence(context.get("parent_case_directories", [])):
            if (
                not isinstance(value, str)
                or re.fullmatch(r"[a-f0-9]{32}", value) is None
            ):
                message = "Saved parent origin escapes its foreground run"
                raise NativeError(message)
            with recovery_evidence(
                root=artifacts.path,
                operation=self.operation,
                fallback=self.directory,
                failures=self.publication_failures,
                parent=artifacts,
            ) as evidence:
                yield parent_resource(
                    directory=path.parent / value,
                    operation=self.operation,
                    transport=self.parent_transport,
                    artifacts=evidence,
                    deadline=self.deadline,
                )

    def _owned_resource(
        self,
        owner: dict[str, object],
        context: dict[str, object],
        outcome: dict[str, object],
        artifacts: Artifacts | RetainedEvidence,
    ) -> None:
        config = saved_configuration(
            owner=owner,
            context=context,
            boundary=self.boundary,
            namespace=self.namespace,
        )
        with recovery_evidence(
            root=artifacts.path,
            operation=self.operation,
            fallback=self.directory,
            failures=self.publication_failures,
            parent=artifacts,
        ) as evidence:
            coordinator = Coordinator(
                config=config,
                transport=self.transport,
                clock=SystemClock(),
                artifacts=evidence,
                run_id=uuid.uuid4().hex,
                recovery_deadline=self.deadline,
            )
            coordinator.phase = "explicit-" + self.operation
            originals = [
                record(value)
                for value in sequence(context.get("retention_originals", []))
                if record(value).get("case_id") == owner.get("case_id")
            ]
            if len(originals) > 1:
                msg = "Original resource authority is ambiguous"
                raise NativeError(msg)
            coordinator.original_retention = originals[0] if originals else None
            if isinstance(context.get("retention_snapshot"), dict):
                coordinator.original_retention_upload = {
                    "request": owner,
                    "snapshot": context["retention_snapshot"],
                }
            resource_preflight(coordinator, owner)
            case = resource_case(owner)
            outcome.update(
                reconcile_case(
                    coordinator=coordinator,
                    case=case,
                    role=outcome["role"],
                    operation=self.operation,
                )
            )
            outcome["artifacts"] = evidence.path.relative_to(
                artifacts.path,
            ).as_posix()
            outcome["status"] = resource_status(
                self.operation,
                complete=outcome.get("cleanup_complete") is True,
            )

    def _resources(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
    ) -> list[dict[str, object]]:
        outcomes: list[dict[str, object]] = []
        # Child consumers must settle before the outer image reservation.
        for path, context in reversed(contexts):
            outcomes.extend(
                self._parents(path=path, context=context, artifacts=artifacts)
            )
            for role, value in record(context.get("owned_requests", {})).items():
                owner = record(value)
                outcome: dict[str, object] = {
                    "context": path.relative_to(self.directory).as_posix(),
                    "role": role,
                    "status": "incomplete",
                    "operation": self.operation,
                }
                outcomes.append(outcome)
                try:
                    self._owned_resource(
                        owner=owner,
                        context=context,
                        outcome=outcome,
                        artifacts=artifacts,
                    )
                except (
                    NativeError,
                    OSError,
                    ValueError,
                    TypeError,
                    InterruptedError,
                ) as error:
                    outcome["original_failure"] = failure_record(
                        "explicit-" + self.operation,
                        error,
                    )
        return outcomes

    def _workspaces(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> None:
        for _path, context in reversed(contexts):
            if "development_workspace" not in context and "development" not in context:
                continue
            with recovery_evidence(
                root=artifacts.path,
                operation=self.operation,
                fallback=self.directory,
                failures=self.publication_failures,
                parent=artifacts,
            ) as evidence:
                outcomes.append(
                    workspace_resource(
                        context=context,
                        operation=self.operation,
                        artifacts=evidence,
                        safe=not self.publication_failures
                        and all(
                            row.get("cleanup_complete") is True
                            and row["status"] in ("cleaned", "already-settled")
                            for row in outcomes
                        ),
                        deadline=self.deadline,
                    )
                )

    def _local_namespace(
        self,
        outer: dict[str, object],
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> None:
        if self.boundary["target_kind"] != "local":
            return
        if self.operation == "collect":
            outcomes.append(
                inspect_local_namespace(
                    context=outer,
                    transport=self.transport,
                    artifacts=artifacts,
                )
            )
        else:
            outcomes.append(
                remove_local_namespace(
                    context=outer,
                    transport=self.transport,
                    artifacts=artifacts,
                    safe=not self.publication_failures
                    and all(
                        row.get("cleanup_complete") is True
                        and row["status"] in ("cleaned", "already-settled")
                        for row in outcomes
                    ),
                )
            )

    def _report(
        self,
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> dict[str, object]:
        complete = not self.publication_failures and all(
            row["status"] in ("collected", "cleaned", "already-settled")
            for row in outcomes
        )
        report: dict[str, object] = {
            "schema": RECONCILIATION_SCHEMA,
            "operation": self.operation,
            "status": "completed" if complete else "incomplete",
            "acceptance_complete": False,
            "test_execution_resumed": False,
            "original_run": str(self.directory),
            "resources": outcomes,
            "artifact_directory": str(artifacts.path),
            "target_kind": self.boundary["target_kind"],
            "target_identity": self.boundary["target_identity"],
            "local_namespace": self.namespace,
            "publication_failures": self.publication_failures,
        }
        if self.deadline is not None:
            try:
                self.deadline.remaining()
            except TimeoutError as error:
                report.update(
                    status="incomplete",
                    original_failure=failure_record("explicit-cleanup", error),
                )
        try:
            artifacts.put(
                RECONCILIATION_REPORT,
                json.dumps(report, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            report.update(
                status="incomplete",
                publication_failure=failure_record("publish-reconciliation", error),
            )
        return report

    def _checkpoint_resources(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
        outcomes: list[dict[str, object]],
    ) -> None:
        """Preserve remote outcomes before a distinct local cleanup can fail."""
        checkpoint = {
            "schema": RECONCILIATION_SCHEMA,
            "operation": self.operation,
            "phase": "owned-resources-observed",
            "local_cleanup_started": False,
            "original_run": str(self.directory),
            "resources": outcomes,
            "original_contexts": original_contexts(self.directory, contexts),
        }
        try:
            artifacts.put(
                RECONCILIATION_CHECKPOINT,
                json.dumps(checkpoint, sort_keys=True).encode() + b"\n",
            )
        except (NativeError, OSError, ValueError) as error:
            self.publication_failures.append(
                failure_record("publish-resource-reconciliation", error),
            )

    def reconcile(
        self,
        contexts: list[tuple[Path, dict[str, object]]],
        artifacts: Artifacts | RetainedEvidence,
    ) -> dict[str, object]:
        """Settle saved children, inspect or settle the namespace, then publish."""
        outcomes = self._resources(contexts, artifacts)
        self._checkpoint_resources(
            contexts=contexts, artifacts=artifacts, outcomes=outcomes
        )
        self._workspaces(contexts=contexts, artifacts=artifacts, outcomes=outcomes)
        self._local_namespace(
            outer=contexts[0][1], artifacts=artifacts, outcomes=outcomes
        )
        return self._report(artifacts, outcomes)
