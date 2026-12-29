"""Fresh authority and foreground locking for explicit collect or cleanup."""

import os
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.common.records import NativeError, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.contracts import SystemClock, Transport
from batocera_gow.host.native.recovery.origins import (
    context_paths,
    lock_context,
    original_history_root,
    saved_boundary,
    saved_namespace,
    target_boundary,
)
from batocera_gow.host.native.recovery.reconciliation import Recovery, recovery_evidence
from batocera_gow.host.native.retention.workflow import workflow_retention
from batocera_gow.host.native_request import (
    MAX_RECOVERY_TIMEOUT_SECONDS,
    RecoveryDeadline,
)


def _recovery_deadline(
    seconds: float | None, *, operation: str, boundary: dict[str, object]
) -> RecoveryDeadline | None:
    if seconds is None:
        return None
    if (
        operation != "cleanup"
        or boundary["target_kind"] != "ssh"
        or isinstance(seconds, bool)
        or not 0 < seconds <= MAX_RECOVERY_TIMEOUT_SECONDS
    ):
        message = (
            "Expected a positive finite SSH cleanup recovery timeout up to "
            f"{MAX_RECOVERY_TIMEOUT_SECONDS} seconds"
        )
        raise NativeError(message)
    return RecoveryDeadline(SystemClock().now() + seconds)


def _require_interrupted_origin(outer: dict[str, object]) -> None:
    if outer.get("cleanup_complete") is True or outer.get("status") not in (
        "running",
        "interrupted",
        "failed",
        "incomplete",
    ):
        message = "Recovery timeout requires an unsettled interrupted SSH run"
        raise NativeError(message)


def reconcile_run(  # noqa: PLR0913 - Preserve the public recovery API.
    directory: Path,
    *,
    operation: str,
    transport: Transport,
    target: str,
    authorized_target: str | None,
    host_root: str,
    authorized_root: str | None,
    enabled: bool,
    parent_transport: Transport | None = None,
    output_root: Path | None = None,
    recovery_timeout_seconds: float | None = None,
) -> dict[str, object]:
    """Reconcile saved resources with fresh exact target/root permission.

    Original reports and context remain immutable. A separate private operation
    directory records collection or cleanup. No creation, lease renewal, input,
    execution, retry, or success promotion is performed.
    A supplied recovery timeout is shared across the entire unsettled SSH cleanup
    without changing saved timing or checking unrelated diagnostic history.
    """
    if operation not in ("collect", "cleanup"):
        message = "Explicit collect or cleanup operation required"
        raise NativeError(message)
    if not enabled or target != authorized_target or host_root != authorized_root:
        message = "Fresh exact target/resource authorization required"
        raise NativeError(message)
    if os.environ.get("PYTEST_XDIST_WORKER"):
        message = "Foreground reconciliation refuses parallel workers"
        raise NativeError(message)
    boundary = target_boundary(transport, target)
    deadline = _recovery_deadline(
        seconds=recovery_timeout_seconds, operation=operation, boundary=boundary
    )
    if not directory.is_dir():
        directory = directory.parent
    with ExitStack() as stack:
        contexts = [
            (path, lock_context(stack, path)) for path in context_paths(directory)
        ]
        for _path, context in contexts:
            saved_boundary(context=context, boundary=boundary, host_root=host_root)
        outer = contexts[0][1]
        if deadline is not None:
            _require_interrupted_origin(outer)
        namespace = saved_namespace(
            context=outer, boundary=boundary, host_root=host_root
        )
        if (
            parent_transport is not None
            and target_boundary(parent_transport, target) != boundary
        ):
            message = "Parent target boundary differs from fresh authority"
            raise NativeError(message)
        history_root = original_history_root(outer, directory)
        recovery = Recovery(
            directory=directory,
            operation=operation,
            transport=transport,
            parent_transport=parent_transport,
            boundary=boundary,
            namespace=namespace,
            deadline=deadline,
        )
        with recovery_evidence(
            root=history_root if output_root is None else output_root,
            operation=operation,
            fallback=directory,
            failures=recovery.publication_failures,
        ) as artifacts:
            recovery.publish_owner(contexts, artifacts)
            if deadline is None and isinstance(artifacts, Artifacts):
                workflow_retention(
                    artifacts=artifacts,
                    project_root=Path.cwd(),
                    environment=os.environ,
                    request=transport.request,
                    target=target,
                    target_kind=text(boundary["target_kind"]),
                    host_root=host_root,
                )
            result = recovery.reconcile(contexts, artifacts)
            recovery.publish_settlement(artifacts, result)
    if (
        deadline is None
        and isinstance(artifacts, Artifacts)
        and not recovery.publication_failures
    ):
        workflow_retention(
            artifacts=artifacts,
            project_root=Path.cwd(),
            environment=os.environ,
            request=transport.request,
            target=target,
            target_kind=text(boundary["target_kind"]),
            host_root=host_root,
        )
    return result
