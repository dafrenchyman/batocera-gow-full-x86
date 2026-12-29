"""Retirement fixtures."""

import json
from collections.abc import Sequence
from itertools import cycle
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from batocera_gow.common.files import identity
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
)
from tests.integration.local.output.reference_fixtures import (
    container as reference_container,
)
from tests.integration.local.output.reference_fixtures import synthetic_proc


def reconcile_snapshot_history(
    *,
    artifact_root: Path,
    root: Path,
    state: OwnedState,
    upload: SnapshotUpload,
    output_root: Path,
) -> None:
    """Reconcile twice without changing the original failed run or epoch pins."""

    class ReconciliationTransport:
        target_kind = "ssh"
        target = "fixture"
        target_identity = None

        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "image_preflight":
                return {"root_pin": identity(root.stat())}
            return DockerObservation({**value, "timeout": timeout}).dispatch()

    for _attempt in range(2):
        reconciled = reconcile_run(
            artifact_root,
            operation="cleanup",
            transport=ReconciliationTransport(),
            target="fixture",
            authorized_target="fixture",
            host_root=str(root),
            authorized_root=str(root),
            enabled=True,
            output_root=output_root,
        )
        assert reconciled["status"] == "completed", reconciled
        assert reconciled["acceptance_complete"] is False
        assert not state.path.exists()
        assert not upload.path.exists()
        result_path = Path(str(reconciled["artifact_directory"]))
        checkpoint = json.loads(
            (result_path / "reconciliation-resources.json").read_bytes()
        )
        assert checkpoint["local_cleanup_started"] is False
        assert checkpoint["resources"][0]["cleanup_complete"] is True


def bind_retention_visibility(
    *, monkeypatch: pytest.MonkeyPatch, proc: Path, system: Path
) -> None:
    """Bind both original snapshot observers to the same explicit kernel fixture."""
    scan = scan_local

    def inspect_kernel(matches: ReferenceMatches, _proc: Path, _system: Path) -> None:
        scan(matches, proc, system)

    monkeypatch.setattr(
        "batocera_gow.host.remote_payload.native.retention.references.scan_local",
        inspect_kernel,
    )
    monkeypatch.setattr(
        "batocera_gow.host.remote_payload.native.retention.observer.scan_local",
        inspect_kernel,
    )


def install_snapshot_visibility(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Use complete synthetic kernel/Docker observations for the owned target."""
    proc, system = synthetic_proc(tmp_path / "visibility")
    bind_retention_visibility(monkeypatch=monkeypatch, proc=proc, system=system)
    monkeypatch.setattr(DockerObservation, "containers", [])
    monkeypatch.setattr(DockerObservation, "lobbies", [])


def retire_with_reordered_docker_mounts(
    request: dict[str, object], tmp_path: Path
) -> dict[str, object]:
    """Read an unrelated stopped container's same mounts in different orders."""
    foreign_state = tmp_path / "foreign-state"
    foreign_state.write_bytes(b"unrelated stopped-container data")
    mounts = [
        {"Type": "bind", "Source": str(foreign_state), "Destination": "/opt/foreign"},
        {"Type": "volume", "Source": "foreign", "Destination": "/var/foreign"},
    ]
    rows = cycle(
        [
            reference_container(mounts=mounts, binds=None),
            reference_container(mounts=mounts[::-1], binds=None),
        ]
    )

    class ReorderedMounts(DockerObservation):
        containers: Sequence[dict[str, object]] = (next(rows),)

        def command_result(
            self, argv: list[str], data: str | None = None
        ) -> CompletedProcess[str]:
            self.containers = (next(rows),)
            return super().command_result(argv, data)

    result = ReorderedMounts(request).dispatch()
    assert foreign_state.read_bytes() == b"unrelated stopped-container data"
    return result
