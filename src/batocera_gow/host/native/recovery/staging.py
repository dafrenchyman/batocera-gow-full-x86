"""Settled staging preview and freshly authorized guarded retirement."""

import json
import uuid
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.artifacts.registration import retention_registration
from batocera_gow.host.native.contracts import SystemClock, Transport
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.failures import failure_record
from batocera_gow.host.native.recovery.origins import (
    CONTEXT_SCHEMA,
    MAX_CONTEXTS,
    context_paths,
    lock_context,
    original_history_root,
    saved_boundary,
    saved_configuration,
    saved_namespace,
    staging_settled,
    target_boundary,
)
from batocera_gow.host.native.recovery.records import (
    RECONCILIATION_OWNER,
    reconciliation_operation,
)
from batocera_gow.host.native.recovery.resources import resource_case
from batocera_gow.host.native.recovery.workspace import (
    workspace_path,
    workspace_resource,
)
from batocera_gow.host.output.references import ReferenceScanner
from batocera_gow.runtime.integration_cases import MANIFEST_VERSION


def _staging_reconciled(directory: Path, contexts: list[dict[str, object]]) -> bool:
    """Admit original explicit cleanup proof without rewriting interrupted context."""
    history = original_history_root(contexts[0], directory)
    if not history.exists():
        return False
    entries = list(history.iterdir())
    if len(entries) > MAX_CONTEXTS:
        msg = "Staging reconciliation inventory exceeds its bound"
        raise NativeError(msg)
    for entry in entries:
        owner_path = entry / RECONCILIATION_OWNER
        if entry.is_symlink() or not entry.is_dir() or not owner_path.exists():
            continue
        owner = record(json.loads(read_private_artifact(owner_path)))
        if owner.get("original_run") != str(directory):
            continue
        operation = reconciliation_operation(entry)
        if (
            operation is not None
            and operation.original == directory
            and operation.operation == "cleanup"
            and operation.completed
        ):
            return True
    return False


def preview_settled_staging(directory: Path) -> dict[str, object]:
    """Read original staging ownership and settlement without locks or target I/O.

    Interrupted or incomplete runs require explicit cleanup from that original
    run before a sweep can consider any of their staging.
    """
    contexts: list[dict[str, object]] = []
    for path in context_paths(directory):
        retention_registration(path.parent)
        context = record(json.loads(read_private_artifact(path)))
        if (
            context.get("schema") != CONTEXT_SCHEMA
            or context.get("manifest_version") != MANIFEST_VERSION
        ):
            msg = "Unsupported saved staging context"
            raise NativeError(msg)
        contexts.append(context)
    settled = all(staging_settled(context) for context in contexts)
    settled = settled or _staging_reconciled(directory, contexts)
    return {
        "directory": str(directory),
        "status": "eligible" if settled else "deferred",
        "reason": None if settled else "explicit-cleanup-from-run-required",
        "resources": [
            {
                "development_snapshot": record(context["development"]).get("snapshot")
                if context.get("development") is not None
                else None,
                "development_workspace": record(context["development_workspace"]).get(
                    "path"
                )
                if context.get("development_workspace") is not None
                else None,
                "owned_request_count": len(
                    sequence(context.get("retention_originals", []))
                ),
                "owned_cases": [
                    {
                        key: record(original).get(key)
                        for key in ("case_id", "target_kind", "target", "host_root")
                    }
                    for original in sequence(context.get("retention_originals", []))
                ],
            }
            for context in contexts
        ],
    }


@dataclass(frozen=True)
class StagingTarget:
    """Fresh target inputs for one sweep, never replayed authorization grants."""

    transport: Transport
    target: str
    host_root: str


_SETTLED_STAGING_OUTCOMES = ("retired", "absent", "cleaned", "already-settled")


def _sweep_staging_request(
    coordinator: Coordinator,
    context: dict[str, object],
    owner: dict[str, object],
    original_run: Path,
    artifacts: Artifacts,
) -> dict[str, object]:
    original = [
        record(item)
        for item in sequence(context.get("retention_originals", []))
        if record(item).get("case_id") == owner.get("case_id")
    ]
    if len(original) != 1:
        msg = "Original settled resource authority is unavailable"
        raise NativeError(msg)
    coordinator.original_retention = original[0]
    if isinstance(context.get("retention_snapshot"), dict):
        coordinator.original_retention_upload = {
            "request": owner,
            "snapshot": context["retention_snapshot"],
        }
    case = resource_case(owner)
    coordinator.preflight = {"root_pin": original[0]["root_pin"]}
    action = "image_retire_settled"
    bindings = coordinator.base(action, case)
    settlement = {
        "schema": 1,
        "cleanup_complete": True,
        "status": context.get("status")
        if context.get("cleanup_complete") is True
        and context.get("status")
        in ("passed", "failed", "blocked", "visual review pending")
        else "reconciled",
        "ended_utc": context.get("ended_utc"),
        **{
            key: bindings[key]
            for key in (
                "case_id",
                "token",
                "pin",
                "root_pin",
                "image",
                "build_id",
                "target_kind",
                "target",
                "host_root",
            )
        },
    }
    result = coordinator.call(
        action=action,
        deadline=coordinator.clock.now() + coordinator.config.budgets.cleanup,
        case=case,
        startup_resolved=True,
        staging_settlement=settlement,
        staging_intent={
            "schema": 1,
            "operation": artifacts.path.name,
            "directory": str(artifacts.path),
            "original_run": str(original_run),
        },
        retention_parent_roots=context.get("retention_parent_roots", []),
    )
    return {
        "status": "absent"
        if result.get("already_absent") is True
        else "retired"
        if result.get("removed") is True
        else "deferred",
        "observation": result,
    }


def sweep_settled_staging(
    directory: Path,
    *,
    target: StagingTarget,
    references: ReferenceScanner,
    output_root: Path,
) -> dict[str, object]:
    """Retire settled original staging only, never stop or revoke a consumer.

    The caller supplies fresh exact target/root authority. Existing original
    foreground locks and kernel/container/snapshot guards are reused. Required
    durable intent precedes deletion and observed outcomes follow. This does
    not call recovery cleanup, resume tests or run diagnostic retention.
    """
    preview = preview_settled_staging(directory)
    if preview["status"] != "eligible":
        return preview
    boundary = target_boundary(target.transport, target.target)
    with ExitStack() as stack:
        contexts = [
            (path, lock_context(stack, path)) for path in context_paths(directory)
        ]
        for _path, context in contexts:
            saved_boundary(
                context=context, boundary=boundary, host_root=target.host_root
            )
        # Re-read settlement under every original foreground lock.
        if preview_settled_staging(directory)["status"] != "eligible":
            msg = "Staging settlement changed before sweep"
            raise NativeError(msg)
        namespace = saved_namespace(
            context=contexts[0][1], boundary=boundary, host_root=target.host_root
        )
        local_paths = [
            workspace_path(context)[0]
            for _path, context in contexts
            if "development_workspace" in context
        ]
        protected = references.protected(local_paths)
        if protected:
            return {
                "directory": str(directory),
                "status": "deferred",
                "reason": "actual-or-unknown-use",
                "protected": list(protected.values()),
            }
        with Artifacts(output_root, uuid.uuid4().hex) as artifacts:
            artifacts.put(
                "staging-retirement-intent.json",
                json.dumps(
                    {
                        "schema": 1,
                        "original_run": str(directory),
                        "contexts": [
                            {"path": str(path), "context": context}
                            for path, context in contexts
                        ],
                    },
                    sort_keys=True,
                ).encode()
                + b"\n",
            )
            outcomes: list[dict[str, object]] = []
            for path, context in reversed(contexts):
                for role, value in record(context.get("owned_requests", {})).items():
                    try:
                        owner = record(value)
                        config = saved_configuration(
                            owner=owner,
                            context=context,
                            boundary=boundary,
                            namespace=namespace,
                        )
                        coordinator = Coordinator(
                            config=config,
                            transport=target.transport,
                            clock=SystemClock(),
                            artifacts=artifacts,
                            run_id=uuid.uuid4().hex,
                        )
                        coordinator.phase = "settled-staging:cleanup"
                        outcome = _sweep_staging_request(
                            coordinator=coordinator,
                            context=context,
                            owner=owner,
                            original_run=directory,
                            artifacts=artifacts,
                        )
                    except (NativeError, OSError, ValueError) as error:
                        outcome = {
                            "status": "deferred",
                            "failure": failure_record("settled-staging", error),
                        }
                    outcomes.append({"context": str(path), "role": role, **outcome})
                if "development_workspace" in context:
                    if references.protected([workspace_path(context)[0]]):
                        outcomes.append(
                            {
                                "context": str(path),
                                "status": "deferred",
                                "reason": "actual-or-unknown-local-use",
                            }
                        )
                    else:
                        outcomes.append(
                            workspace_resource(
                                context=context,
                                operation="cleanup",
                                artifacts=artifacts,
                                safe=all(
                                    row.get("status") in _SETTLED_STAGING_OUTCOMES
                                    for row in outcomes
                                ),
                            )
                        )
            result: dict[str, object] = {
                "schema": 1,
                "directory": str(directory),
                "status": "complete"
                if all(
                    row.get("status") in _SETTLED_STAGING_OUTCOMES for row in outcomes
                )
                else "deferred",
                "resources": outcomes,
                "artifact_directory": str(artifacts.path),
            }
            artifacts.put(
                "staging-retirement-outcome.json",
                json.dumps(result, sort_keys=True).encode() + b"\n",
            )
            return result
