"""Explicit native authorization and foreground session assembly."""

import signal
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from types import FrameType
from typing import NoReturn

from batocera_gow.common.records import NativeError
from batocera_gow.host.common import docker_command
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.preparation.configuration import configured_native
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native.transport.sources import checked_source
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.output.workflow import WorkflowCleanup
from batocera_gow.host.qualification.admission import BuildSnapshot, DockerImages
from batocera_gow.host.qualification.commands import SystemProcesses
from batocera_gow.host.qualification.parent_checks import ParentInputChecks
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.project_debug import debug_value


def _interrupt(signum: int, _frame: FrameType | None) -> NoReturn:
    """Route authorized execution interruption through coordinator cleanup."""
    raise InterruptedError("Native execution received signal " + str(signum))


@contextmanager
def _cleanup_signals() -> Iterator[None]:
    """Restore borrowed process signal handlers after serial native ownership."""
    previous = {}
    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.signal(signum, _interrupt)
        yield
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


def require_authorization(  # noqa: PLR0913 - connection knowledge and independent target/root/worker consent must stay explicit.
    *,
    enabled: bool,
    target: str,
    authorized_target: str | None,
    host_root: str,
    authorized_root: str | None,
    workers: str | None,
    worker_environment: Mapping[str, str],
) -> None:
    """Require deliberate effect authorization independently of settings values."""
    if not enabled or target != authorized_target or host_root != authorized_root:
        message = (
            "Native execution requires --authorize-native and exact "
            "target/resource authorization"
        )
        raise NativeError(message)
    if workers not in (None, "0", "no") or worker_environment.get(
        "PYTEST_XDIST_WORKER"
    ):
        message = "Native execution refuses parallel pytest workers"
        raise NativeError(message)


@contextmanager
def open_native_session(  # noqa: PLR0913 - explicit target/root consent and worker safety are independent of settings.
    settings: HostSettings,
    *,
    project_root: Path,
    authorized_target: str | None,
    authorized_root: str | None,
    enabled: bool,
    workers: str | None = None,
    worker_environment: Mapping[str, str],
    session_required: bool = True,
    selectors: tuple[str, ...] | None = None,
    run_id: str | None = None,
    retire_obsolete_images: bool = False,
) -> Iterator[NativeSession]:
    """Own preparation and finalization with an explicit selector scope.

    Session calls default to all cases. Without session services the default
    is image delivery only; device-free system runs supply their selectors.
    """
    if retire_obsolete_images and (session_required or selectors):
        message = "Upload image retirement is only for image preparation without cases"
        raise NativeError(message)
    debug_value(settings.values)
    ssh = settings.ssh()
    host_root = settings.get("BATOCERA_GOW_HOST_ROOT", "/etc/wolf") or "/etc/wolf"
    require_authorization(
        enabled=enabled,
        target=ssh.target,
        authorized_target=authorized_target,
        host_root=host_root,
        authorized_root=authorized_root,
        workers=workers,
        worker_environment=worker_environment,
    )
    root = project_root.resolve()
    build = Path(
        settings.get("BATOCERA_GOW_BUILD_MANIFEST")
        or root / "output/gow-full-x86/build-manifest.json"
    )
    evidence = evidence_directory(root, build)
    stock = Path(
        settings.get("BATOCERA_GOW_STOCK_MANIFEST") or evidence / "stock-manifest.json"
    )
    runtime = Path(settings.get("BATOCERA_GOW_RUNTIME_ROOT") or evidence / "runtime")
    images = DockerImages(docker_command(settings.values))
    snapshot = BuildSnapshot.verify(root, build, runtime, images)
    config = configured_native(
        settings=settings,
        project_root=root,
        build=build,
        stock=stock,
        session_required=session_required,
        selectors=selectors,
    )
    if config.image != snapshot.image or config.build_id != snapshot.build_id:
        message = "Selected build record changed while preparing native configuration"
        raise NativeError(message)
    cleanup = None
    if not session_required and not selectors:
        cleanup = WorkflowCleanup.configured(
            settings=settings,
            snapshot=snapshot,
            manifest=build,
            stock=stock,
            retire_obsolete_images=retire_obsolete_images,
        )
    artifacts = Artifacts(
        Path(
            settings.get("BATOCERA_GOW_OUTPUT")
            or root / "output/diagnostics/integration"
        ),
        uuid.uuid4().hex if run_id is None else run_id,
    )
    try:
        session = NativeSession(
            snapshot,
            config,
            SSHTransport(
                ssh,
                checked_source("remote_payload/native/request.py"),
            ),
            images,
            artifacts,
            workflow_cleanup=cleanup,
        )
        session.parent_input = ParentInputChecks(
            root=root,
            image=snapshot.image,
            build_id=snapshot.build_id,
            processes=SystemProcesses(),
            environment=settings.values,
            remote=SSHTransport(
                ssh,
                files("batocera_gow.host.qualification.parent")
                .joinpath("remote.py")
                .read_text(encoding="utf-8"),
            ),
            native=config,
            debug=config.debug,
        )
        with _cleanup_signals(), session:
            yield session
    finally:
        artifacts.close()
