"""Saved development workspace authority and bounded consumer observations."""

import json
import os
import uuid
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.common.files import identity
from batocera_gow.host.development import consumers
from batocera_gow.host.development.snapshot import MARKER, RUNTIME_ROOT
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native.transport.local import local_target_identity
from batocera_gow.host.native_request import Exchange, RecoveryDeadline
from tests.integration.local.native.operations.recovery_fixtures import (
    FilesystemTransport,
)
from tests.integration.local.native.validation.coordination_fixtures import config


def saved_development(workspace: Path) -> dict[str, object]:
    """Freeze the original tiny source and marker with real filesystem pins."""
    identifier = uuid.uuid4().hex
    snapshot = workspace / ("development-" + identifier)
    runtime = snapshot / "runtime"
    runtime.mkdir(mode=0o700, parents=True)
    snapshot.chmod(0o700)
    (runtime / "runtime.py").write_bytes(b"original source\n")
    (runtime / "runtime-inputs.json").write_bytes(b"original supporting record\n")
    marker = {
        "schema": 1,
        "snapshot": identifier,
        "mode": "development",
        "image": config().image,
        "build_id": config().build_id,
        "mounts": [RUNTIME_ROOT + "/runtime.py", RUNTIME_ROOT + "/" + MARKER],
    }
    (runtime / MARKER).write_text(json.dumps(marker))
    for member in runtime.iterdir():
        member.chmod(0o444)
    runtime.chmod(0o555)
    return {
        "snapshot": identifier,
        "path": str(snapshot),
        "members": ["runtime.py"],
        "mode": "development",
        "packaged_acceptance": False,
        "pin": identity(snapshot.lstat()),
    }


def workspace_record(workspace: Path) -> dict[str, object]:
    """Capture original workspace ownership on this actual local machine."""
    return {
        "schema": 1,
        "path": str(workspace),
        "pin": identity(workspace.lstat()),
        "mode": 0o700,
        "host_identity": local_target_identity(),
    }


def docker_observation(
    monkeypatch: pytest.MonkeyPatch,
    *,
    mounts: list[dict[str, object]],
    visibility: str = "complete",
) -> None:
    """Replace only external Docker process results, not ownership operations."""
    listings = 0

    def exchange(
        command: Sequence[str],
        payload: bytes,
        *,
        timeout: float,
        max_response_bytes: int,
        recovery_deadline: RecoveryDeadline | None,
    ) -> Exchange:
        nonlocal listings
        assert payload == b""
        assert timeout > 0
        assert max_response_bytes > 0
        assert recovery_deadline is None
        if "inspect" in command:
            output = (
                b"{}\n"
                if visibility == "incomplete"
                else json.dumps(mounts).encode() + b"\n"
            )
        else:
            listings += 1
            output = (
                b"another-container\n"
                if visibility == "changing" and listings > 1
                else b"owned-container\n"
            )
        return Exchange(
            stdout=output,
            stderr=b"inventory unavailable" if visibility == "failed" else b"",
            facts={"returncode": 1 if visibility == "failed" else 0},
        )

    monkeypatch.setattr(consumers, "exchange", exchange)


def workspace_context(
    artifacts: Artifacts,
    workspace: Path,
    native: NativeConfig | None = None,
) -> RunContext:
    """Commit the original private workspace authority in a foreground context."""
    native = native or config()
    return RunContext(
        artifacts,
        {
            "target": "test-target",
            "target_kind": "ssh",
            "target_identity": None,
            "host_root": native.host_root,
            "image": native.image,
            "build_id": native.build_id,
            "configuration": native.context_record(),
            "local_namespace": None,
            "development_workspace": workspace_record(workspace),
        },
    )


def recover_workspace(
    artifacts: Artifacts,
    output: Path,
    *,
    operation: str = "cleanup",
) -> dict[str, object]:
    """Reconcile that saved workspace through the freshly authorized public API."""
    return reconcile_run(
        artifacts.path,
        operation=operation,
        transport=FilesystemTransport(),
        target="test-target",
        authorized_target="test-target",
        host_root=config().host_root,
        authorized_root=config().host_root,
        enabled=True,
        output_root=output,
    )


def mount_observation(
    monkeypatch: pytest.MonkeyPatch,
    workspace: Path,
    condition: str,
) -> None:
    """Supply only the original controlled mountinfo bytes for this workspace."""
    original_read = Path.read_text
    device = f"{os.major(workspace.stat().st_dev)}:{os.minor(workspace.stat().st_dev)}"
    mountinfo = f"1 0 {device} / / rw - ext4 /dev/test rw\n"
    if condition == "mount":
        mountinfo += f"2 1 0:99 / {workspace} rw - tmpfs none rw\n"
    elif condition == "mount-alias":
        mountinfo += f"2 1 {device} {workspace} /alias rw - ext4 /dev/test rw\n"
    elif condition == "mount-unknown":
        mountinfo = "incomplete mount record\n"
    elif condition.startswith("namespace"):
        namespace_device = device if condition == "namespace-related" else "0:4"
        root = (
            "opaque-invalid"
            if condition == "namespace-malformed"
            else "net:[4026531840]"
        )
        mountinfo += (
            f"2 1 {namespace_device} {root} "
            "/run/docker/netns/default rw - nsfs nsfs rw\n"
        )

    def read_text(
        path: Path,
        encoding: str | None = None,
        errors: str | None = None,
    ) -> str:
        if str(path) == "/proc/self/mountinfo":
            return mountinfo
        return original_read(path, encoding=encoding, errors=errors)

    monkeypatch.setattr(Path, "read_text", read_text)
