"""Coherent development snapshot staging, upload and retirement."""

import base64
import os
import stat
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.build.inputs import read_input
from batocera_gow.host.development.consumers import local_bind_consumers
from batocera_gow.host.development.image import inspect_image_runtime
from batocera_gow.host.development.snapshot import (
    DevelopmentSnapshot,
    admit_image_runtime,
)
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.preparation.contracts import SessionState
from batocera_gow.host.native.transport.local import local_target_identity
from batocera_gow.host.qualification.admission import DockerImages

_PRIVATE_DIRECTORY_MODE = 0o700


def stage_development(session: SessionState) -> None:
    """Compare the selected image and freeze one source set before upload."""
    if session.config.execution_mode != "development":
        return
    if not isinstance(session.images, DockerImages):
        message = "Development admission requires the selected actual Docker image"
        raise NativeError(message)
    selection = session.config.image_selection
    cases = list(session.applicable)
    session.context.entered(
        "stage-development",
        stage="preparation",
        case_id=None,
        facts={},
    )
    installed = inspect_image_runtime(
        command=session.images.command,
        image=session.config.image,
        root=session.config.project_root,
        destination=session.artifacts.path / "image-compatibility",
        selection=selection,
        cases=cases,
    )
    compatibility = admit_image_runtime(
        root=session.config.project_root,
        installed=installed,
        selection=selection,
        cases=cases,
    )
    session.development_workspace = Path(
        tempfile.mkdtemp(prefix="gow-development-", dir="/tmp")
    )
    session.development_workspace_pin = identity(session.development_workspace.lstat())
    session.context.state["development_workspace"] = {
        "path": str(session.development_workspace),
        "schema": 1,
        "host_identity": local_target_identity(),
        "mode": 0o700,
        "pin": session.development_workspace_pin,
    }
    session.context.commit()
    session.development = DevelopmentSnapshot.create(
        root=session.config.project_root,
        parent=session.development_workspace,
        selection=selection,
        image=session.config.image,
        build_id=session.config.build_id,
        compatibility=compatibility,
    )
    session.context.state["development"] = {
        **session.development.record(),
        "pin": identity(session.development.path.lstat()),
    }
    session.context.commit()
    session.artifacts.put(
        "development-snapshot.json",
        read_input(session.development.path / "runtime/.development-snapshot.json"),
    )
    session.context.completed("stage-development", facts=session.development.record())


def upload_development(
    session: SessionState,
    coordinator: Coordinator,
    reservation: NativeCase,
) -> None:
    """Upload/freeze the coherent set before allocating any consuming case."""
    snapshot = session.development
    if snapshot is None:
        return
    session.remote_development_started = True
    result = coordinator.call(
        "image_development_begin",
        time.monotonic() + session.config.budgets.call,
        reservation,
        snapshot_id=snapshot.identifier,
    )
    remote = str(
        Path(session.config.host_root)
        / "test-runs"
        / reservation.case_id
        / ".native-control"
        / ("development-" + snapshot.identifier)
        / "runtime"
    )
    if result.get("path") != remote or result.get("snapshot") != snapshot.identifier:
        message = "Target source allocation differs from owned reservation"
        raise NativeError(message)
    files: list[str] = []
    batch: list[dict[str, object]] = []
    batch_bytes = 0
    for path in sorted((snapshot.path / "runtime").rglob("*")):
        if not path.is_file():
            continue
        name = path.relative_to(snapshot.path / "runtime").as_posix()
        data = read_input(path)
        if batch and batch_bytes + len(data) > 512 * 1024:
            coordinator.call(
                "image_development_put",
                time.monotonic() + session.config.budgets.call,
                reservation,
                snapshot_id=snapshot.identifier,
                files=batch,
            )
            batch = []
            batch_bytes = 0
        batch.append(
            {
                "name": name,
                "content": base64.b64encode(data).decode("ascii"),
                "executable": bool(path.stat().st_mode & 0o111),
            }
        )
        batch_bytes += len(data)
        files.append(name)
    if batch:
        coordinator.call(
            "image_development_put",
            time.monotonic() + session.config.budgets.call,
            reservation,
            snapshot_id=snapshot.identifier,
            files=batch,
        )
    frozen = coordinator.call(
        "image_development_freeze",
        time.monotonic() + session.config.budgets.call,
        reservation,
        snapshot_id=snapshot.identifier,
        files=files,
    )
    if (
        frozen.get("frozen") is not True
        or frozen.get("path") != remote
        or frozen.get("files") != len(files)
    ):
        message = "Target development upload is incomplete"
        raise NativeError(message)
    session.config = replace(
        session.config,
        development_snapshot=snapshot.identifier,
        development_mounts=tuple(snapshot.mounts(remote)),
    )
    coordinator.config = session.config
    session.parent_input = replace(session.parent_input, native=session.config)
    session.context.state["configuration"] = session.config.context_record()
    session.context.state["development"] = {
        **record(session.context.state["development"]),
        "remote_runtime": remote,
        "frozen": True,
    }
    session.context.commit()


def retire_target_development(
    session: SessionState,
    coordinator: Coordinator,
    reservation: NativeCase,
) -> None:
    """Require removal and independent non-use of the original target snapshot."""
    if session.development is None or not session.remote_development_started:
        return
    retired = coordinator.call(
        "image_development_retire",
        time.monotonic() + session.config.budgets.cleanup,
        reservation,
        snapshot_id=session.development.identifier,
    )
    if (
        retired.get("removed") is not True
        or retired.get("non_use_verified") is not True
    ):
        message = "Target development snapshot non-use is unresolved"
        raise NativeError(message)
    session.remote_development_started = False


def retire_local_development(session: SessionState) -> None:
    """Retire the pinned local snapshot after actual consumer inspection."""
    if not isinstance(session.images, DockerImages):
        message = "Local snapshot consumer inspection is unavailable"
        raise NativeError(message)
    if session.development is None:
        message = "Original development snapshot is unavailable"
        raise NativeError(message)
    saved = record(session.context.state.get("development"))
    if saved.get("pin") != identity(session.development.path.lstat()):
        message = "Original local development snapshot identity changed"
        raise NativeError(message)
    session.development.retire(
        consumers=local_bind_consumers(session.images.command),
        visibility_complete=True,
    )
    session.context.state["development_retired"] = True


def remove_development_workspace(session: SessionState) -> None:
    """Remove only the original private development workspace."""
    if session.development_workspace is None:
        message = "Original development workspace is unavailable"
        raise NativeError(message)
    descriptor = open_directory(session.development_workspace)
    try:
        observed = os.fstat(descriptor)
        if (
            identity(observed) != session.development_workspace_pin
            or stat.S_IMODE(observed.st_mode) != _PRIVATE_DIRECTORY_MODE
        ):
            message = "Original development workspace identity changed"
            raise NativeError(message)
    finally:
        os.close(descriptor)
    session.development_workspace.rmdir()
    session.context.state["development_workspace_removed"] = True
