"""Durable foreground context and its single foreground lock lifetime."""

import copy
import json
import os
import time
from collections.abc import Mapping

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.creator import register_owner
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.validation.structured_preservation import (
    assess_preservation,
)
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION

MAX_OPERATIONS = 128


class RunContext:
    """Current bounded state, not an event service or resumable job.

    Context is committed before effects. Checkpoint publication failure prevents
    new effects; cleanup callers may explicitly record it and continue cleanup.
    """

    def __init__(self, artifacts: Artifacts, context: Mapping[str, object]) -> None:
        """Commit immutable selection and mutable owner context before allocation."""
        self.artifacts = artifacts
        register_owner(artifacts)
        artifacts.claim_foreground()
        self.state: dict[str, object] = {
            **context,
            "schema": 2,
            "manifest_version": MANIFEST_VERSION,
            "history_root": str(artifacts.history_root),
            "status": "running",
            "owner_pid": os.getpid(),
            "clock_domain": "host-monotonic",
            "operations": [],
            "original_failure": None,
            "secondary_failures": [],
            "retention_originals": [],
        }
        self.operations: list[dict[str, object]] = []
        self.failures: list[dict[str, object]] = []
        self._authority_fields = (
            "target_kind",
            "target",
            "target_identity",
            "image",
            "build_id",
            "selection",
            "host_root",
        )
        self._target_binding = copy.deepcopy(
            {key: context[key] for key in self._authority_fields if key in context}
        )
        self._namespace_binding = copy.deepcopy(context.get("local_namespace"))
        if (
            artifacts.parent is not None
            and artifacts.parent.case_id is None
            and "shared_run_report" not in context
        ):
            self.state["shared_run_report"] = str(
                artifacts.parent.path / "session-report.json"
            )
        self.commit()

    def commit(self) -> None:
        """Atomically publish readable state without overwriting original evidence."""
        if (
            assess_preservation(
                self._target_binding,
                {
                    key: self.state[key]
                    for key in self._authority_fields
                    if key in self.state
                },
            ).get("equivalent")
            is not True
        ):
            message = "Immutable foreground target binding changed"
            raise NativeError(message)
        namespace = self.state.get("local_namespace")
        if self._namespace_binding is None:
            if namespace is not None:
                message = (
                    "Foreground namespace plan was not committed before allocation"
                )
                raise NativeError(message)
        else:
            original = record(self._namespace_binding)
            current = record(namespace)
            if (
                "pin" not in original
                or "pin" not in current
                or assess_preservation(
                    {key: value for key, value in original.items() if key != "pin"},
                    {key: value for key, value in current.items() if key != "pin"},
                ).get("equivalent")
                is not True
                or (
                    original["pin"] is not None
                    and assess_preservation(
                        {"pin": original["pin"]},
                        {"pin": current["pin"]},
                    ).get("equivalent")
                    is not True
                )
                or (current["pin"] is not None and not isinstance(current["pin"], dict))
            ):
                message = "Immutable foreground namespace ownership changed"
                raise NativeError(message)
            if original["pin"] is None and current["pin"] is not None:
                self._namespace_binding = copy.deepcopy(current)
        self.state["last_activity_utc"] = time.time()
        self.state["operations"] = self.operations
        self.state["secondary_failures"] = self.failures
        self.artifacts.replace(
            "run-context.json", json.dumps(self.state, sort_keys=True).encode() + b"\n"
        )
        self.artifacts.replace(
            "progress.json",
            json.dumps(
                {
                    key: self.state.get(key)
                    for key in (
                        "schema",
                        "status",
                        "stage",
                        "case_id",
                        "last_entered",
                        "last_completed",
                        "last_activity_utc",
                    )
                },
                sort_keys=True,
            ).encode()
            + b"\n",
        )

    def entered(
        self,
        operation: str,
        *,
        stage: str,
        case_id: str | None,
        facts: Mapping[str, object],
    ) -> None:
        """Checkpoint acquired pins/deadline before a fallible suboperation."""
        self.state.update(stage=stage, case_id=case_id, last_entered=operation)
        self.operations.append(
            {
                "operation": operation,
                "stage": stage,
                "case_id": case_id,
                "status": "entered",
                **facts,
            }
        )
        if len(self.operations) > MAX_OPERATIONS:
            del self.operations[0]
            self.state["operations_truncated"] = True
        self.commit()

    def completed(
        self, operation: str, facts: Mapping[str, object] | None = None
    ) -> None:
        """Retain completion separately from merely entering an operation."""
        self.state["last_completed"] = operation
        if self.operations and self.operations[-1]["operation"] == operation:
            self.operations[-1].update(status="completed", observed=dict(facts or {}))
        self.commit()

    def failed(
        self,
        operation: str,
        error: BaseException,
        operands: Mapping[str, object] | None = None,
    ) -> None:
        """Keep the first cause when collection/cleanup/publication also fails."""
        failure = failure_record(operation, error, operands)
        if self.state["original_failure"] is None:
            self.state["original_failure"] = failure
        elif len(self.failures) < MAX_OPERATIONS:
            self.failures.append(failure)
        self.commit()

    def settled(
        self,
        status: str,
        *,
        cleanup_complete: bool,
        keep_foreground: bool = False,
    ) -> None:
        """Publish terminal facts and release ownership unless final work remains."""
        if status not in (
            "passed",
            "failed",
            "blocked",
            "interrupted",
            "visual review pending",
            "incomplete",
        ):
            message = "Invalid foreground terminal status"
            raise NativeError(message)
        self.state.update(
            status=status, cleanup_complete=cleanup_complete, ended_utc=time.time()
        )
        self.commit()
        if not keep_foreground:
            self.close()

    def close(self) -> None:
        """End foreground ownership, leaving unfinished progress explicitly unknown."""
        self.artifacts.release_foreground()
