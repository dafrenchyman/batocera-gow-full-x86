"""Settled staging sweep consumes real native allocation and recovery owners."""

import base64
import json
import os
import shlex
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.contracts import SystemClock
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native.recovery.staging import (
    StagingTarget,
    preview_settled_staging,
    sweep_settled_staging,
)
from batocera_gow.host.output.references import ReferenceScanner
from batocera_gow.host.remote_payload.native.retention import observer, references
from tests.integration.local.native.recovery.staging_fixtures import StagingTransport
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.output.reference_fixtures import (
    scanner,
    synthetic_proc,
)


@pytest.fixture
def staging_view(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[StagingTransport, ReferenceScanner, Path]:
    """Supply isolated proc/sys/Docker protocols without live daemon or sudo."""
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    reference_scan = scanner(root=visibility, proc=proc, system=system, containers=[])

    def paths(*parts: str | os.PathLike[str]) -> Path:
        path = Path(*parts)
        return {"/proc": proc, "/sys": system}.get(str(path), path)

    monkeypatch.setattr(observer, "Path", paths)
    monkeypatch.setattr(references, "Path", paths)
    monkeypatch.setenv("DOCKER", shlex.join(reference_scan.docker))
    monkeypatch.setenv(
        "REFERENCE_CONTAINERS", reference_scan.environment["REFERENCE_CONTAINERS"]
    )
    monkeypatch.setenv("PATH", str(tmp_path / "no-sudo-or-live-docker"))
    return StagingTransport(), reference_scan, proc


@pytest.mark.parametrize(
    "blocker", ["none", "lease", "process", "stopped", "visibility", "marker"]
)
def test_settled_staging_removes_only_original_unused_state_and_never_stops_consumers(
    tmp_path: Path,
    staging_view: tuple[StagingTransport, ReferenceScanner, Path],
    blocker: str,
) -> None:
    """Retire only original unused state and preserve every actual nonuse blocker."""
    host = tmp_path / "host"
    host.mkdir(mode=0o700)
    foreign = host / "operator-state"
    foreign.write_bytes(b"operator")
    native = replace(
        config(),
        host_root=str(host),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    transport, references, proc = staging_view
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "selection": native.image_selection.record(),
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            native, transport, SystemClock(), artifacts, uuid.uuid4().hex
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"), 2
        )
        case = NativeCase(
            name="image-reservation",
            case_id=uuid.uuid4().hex + "-reservation",
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 2, case)
        owned = host / "test-runs" / case.case_id
        assert preview_settled_staging(artifacts.path)["status"] == "deferred"
        assert (
            sweep_settled_staging(
                artifacts.path,
                target=StagingTarget(
                    transport=transport, target="test-target", host_root=str(host)
                ),
                references=references,
                output_root=tmp_path / "cleanup",
            )["reason"]
            == "explicit-cleanup-from-run-required"
        )
        assert owned.is_dir()
        context.settled("failed", cleanup_complete=True)
        assert case.token not in json.dumps(preview_settled_staging(artifacts.path))
        if blocker == "lease":
            (owned / ".native-control/lease").write_bytes(b"must not revoke")
        elif blocker == "process":
            (proc / "123/fd/9").symlink_to(
                owned / ".native-control", target_is_directory=True
            )
        elif blocker == "stopped":
            transport.containers = [
                {
                    "Id": "f" * 64,
                    "Image": native.image,
                    "Name": "/foreign-stopped",
                    "Config": {"Labels": {}},
                    "State": {"Running": False},
                    "HostConfig": {"Binds": None},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(owned),
                            "Destination": "/consumer",
                        }
                    ],
                }
            ]
        elif blocker == "visibility":
            (proc / "123/maps").unlink()
        elif blocker == "marker":
            (owned / ".native-owner").write_bytes(b"foreign owner")
        original = read_private_artifact(artifacts.path / "run-context.json")
        result = sweep_settled_staging(
            artifacts.path,
            target=StagingTarget(
                transport=transport, target="test-target", host_root=str(host)
            ),
            references=references,
            output_root=tmp_path / "cleanup",
        )
        assert result["status"] == ("complete" if blocker == "none" else "deferred")
        assert owned.exists() is (blocker != "none")
        assert foreign.read_bytes() == b"operator"
        assert read_private_artifact(artifacts.path / "run-context.json") == original
        report = Path(str(result["artifact_directory"]))
        assert (report / "staging-retirement-intent.json").is_file()
        assert (report / "staging-retirement-outcome.json").is_file()


def test_interrupted_original_requires_explicit_recovery_even_after_creator_closes(
    tmp_path: Path, staging_view: tuple[StagingTransport, ReferenceScanner, Path]
) -> None:
    """Require original explicit recovery before admitting interrupted staging."""
    host = tmp_path / "host"
    host.mkdir(mode=0o700)
    native = replace(
        config(),
        host_root=str(host),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    transport = staging_view[0]
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "selection": native.image_selection.record(),
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            native, transport, SystemClock(), artifacts, uuid.uuid4().hex
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"), 2
        )
        case = NativeCase(
            name="image-reservation",
            case_id=uuid.uuid4().hex + "-reservation",
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 2, case)
        context.settled("interrupted", cleanup_complete=False)
        original = read_private_artifact(artifacts.path / "run-context.json")
        assert (
            preview_settled_staging(artifacts.path)["reason"]
            == "explicit-cleanup-from-run-required"
        )
        result = reconcile_run(
            artifacts.path,
            operation="cleanup",
            transport=transport,
            target="test-target",
            authorized_target="test-target",
            host_root=str(host),
            authorized_root=str(host),
            enabled=True,
        )
        assert result["status"] == "completed"
        assert preview_settled_staging(artifacts.path)["status"] == "eligible"
        assert read_private_artifact(artifacts.path / "run-context.json") == original


def test_live_foreground_owner_cannot_be_swept_even_with_terminal_context(
    tmp_path: Path, staging_view: tuple[StagingTransport, ReferenceScanner, Path]
) -> None:
    """Preserve the live foreground owner despite a terminal context record."""
    host = tmp_path / "host"
    host.mkdir(mode=0o700)
    transport, references, _proc = staging_view
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "target_kind": "ssh",
                "target": "test-target",
                "target_identity": None,
                "host_root": str(host),
            },
        )
        context.state.update(status="failed", cleanup_complete=True, ended_utc=1.0)
        context.commit()
        try:
            with pytest.raises(NativeError, match="still active"):
                sweep_settled_staging(
                    artifacts.path,
                    target=StagingTarget(
                        transport=transport, target="test-target", host_root=str(host)
                    ),
                    references=references,
                    output_root=tmp_path / "cleanup",
                )
            assert not (tmp_path / "cleanup").exists()
        finally:
            context.close()


@pytest.mark.parametrize("stopped_consumer", [False, True])
def test_frozen_uploaded_snapshot_sweep_joins_original_epoch_and_preserves_stopped_bind(
    tmp_path: Path,
    staging_view: tuple[StagingTransport, ReferenceScanner, Path],
    *,
    stopped_consumer: bool,
) -> None:
    """Join genuine upload epochs and preserve a stopped snapshot bind consumer."""
    host = tmp_path / "host"
    host.mkdir(mode=0o700)
    native = replace(
        config(),
        host_root=str(host),
        session_required=False,
        roots=None,
        uid=os.getuid(),
        gid=os.getgid(),
        execution_mode="development",
    )
    transport, references, _proc = staging_view
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "image": native.image,
                "build_id": native.build_id,
                "selection": native.image_selection.record(),
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "host_root": str(host),
                "configuration": native.context_record(),
            },
        )
        coordinator = Coordinator(
            native, transport, SystemClock(), artifacts, uuid.uuid4().hex
        )
        coordinator.context = context
        coordinator.preflight = transport.request(
            coordinator.base("image_preflight"), 2
        )
        case = NativeCase(
            name="image-reservation",
            case_id=uuid.uuid4().hex + "-reservation",
            token=uuid.uuid4().hex + uuid.uuid4().hex,
            payload={},
            runner={},
        )
        coordinator.call("image_allocate", coordinator.clock.now() + 2, case)
        home = host / "test-runs" / case.case_id
        upload = SnapshotUpload(home, uuid.uuid4().hex)
        upload.begin()
        payloads = {
            ".development-snapshot.json": json.dumps(
                {
                    "mode": "development",
                    "snapshot": upload.identifier,
                    "mounts": ["batocera_gow"],
                }
            ).encode(),
            "batocera_gow/__init__.py": b"",
        }
        upload.put(
            [
                {"name": name, "content": base64.b64encode(data).decode("ascii")}
                for name, data in payloads.items()
            ]
        )
        coordinator.call(
            "image_development_freeze",
            coordinator.clock.now() + 2,
            case,
            snapshot_id=upload.identifier,
            files=list(payloads),
        )
        coordinator.config = replace(
            native,
            development_snapshot=upload.identifier,
            development_mounts=(
                {
                    "source": str(upload.path / "runtime/batocera_gow"),
                    "destination": "/opt/gow-full-x86/batocera_gow",
                    "mode": "ro",
                },
            ),
        )
        coordinator.call("image_snapshot", coordinator.clock.now() + 2, case)
        context.settled("failed", cleanup_complete=True)
        original = read_private_artifact(artifacts.path / "run-context.json")
        if stopped_consumer:
            transport.containers = [
                {
                    "Id": "f" * 64,
                    "Image": native.image,
                    "Name": "/foreign-stopped",
                    "Config": {"Labels": {}},
                    "State": {"Running": False},
                    "HostConfig": {"Binds": None},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(upload.path / "runtime"),
                            "Destination": "/consumer",
                        }
                    ],
                }
            ]
        result = sweep_settled_staging(
            artifacts.path,
            target=StagingTarget(
                transport=transport, target="test-target", host_root=str(host)
            ),
            references=references,
            output_root=tmp_path / "cleanup",
        )
        assert result["status"] == ("deferred" if stopped_consumer else "complete")
        assert upload.path.exists() is stopped_consumer
        assert home.exists() is stopped_consumer
        assert read_private_artifact(artifacts.path / "run-context.json") == original


@pytest.mark.parametrize("ended", [True, float("nan"), float("inf")])
def test_invalid_terminal_time_does_not_create_settled_staging_authority(
    tmp_path: Path, ended: object
) -> None:
    """Reject booleans and nonfinite clocks as settlement authority."""
    with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
        context = RunContext(artifacts, {})
        context.settled("failed", cleanup_complete=True)
        artifacts.replace(
            "run-context.json",
            json.dumps({**context.state, "ended_utc": ended}).encode("utf-8"),
        )
        before = read_private_artifact(artifacts.path / "run-context.json")
        assert preview_settled_staging(artifacts.path)["status"] == "deferred"
        assert read_private_artifact(artifacts.path / "run-context.json") == before
