"""Explicit workflow scheduling with current borrowed target authority."""

import time
from collections.abc import Callable, Mapping
from pathlib import Path

from batocera_gow.host.common import docker_command
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.retention.observation import AuthorizedUseObserver
from batocera_gow.host.native.retention.operation import DiagnosticRetention
from batocera_gow.host.native.retention.policy import RetentionPolicy
from batocera_gow.host.output.references import ReferenceScanner


# Each dependency carries caller-owned policy, transport or resource authority.
def workflow_retention(  # noqa: PLR0913
    *,
    artifacts: Artifacts,
    project_root: Path,
    environment: Mapping[str, str],
    request: Callable[[dict[str, object], float], dict[str, object]] | None = None,
    target: str | None = None,
    target_kind: str | None = None,
    host_root: str | None = None,
    references: ReferenceScanner | None = None,
) -> list[dict[str, object]]:
    """Apply the owned lifecycle policy with fresh current authority, or defer.

    This is an effectful workflow hook, never a report/list/composition reader.
    No saved grant is replayed. Missing resource visibility remains an explicit
    per-owner deferral. Caller owns authorization for the current transport.
    """
    references = references or ReferenceScanner(
        root=project_root,
        docker=docker_command(environment),
        environment=environment,
    )
    observer = AuthorizedUseObserver(
        references=references,
        request=request,
        target=target,
        target_kind=target_kind,
        host_root=host_root,
    )
    active = artifacts if artifacts.descriptor >= 0 else None
    return DiagnosticRetention(
        policy=RetentionPolicy(),
        references=references,
        observe=observer,
        active_artifacts=active,
        now=time.time,
    ).workflow_pass(artifacts.history_root)
