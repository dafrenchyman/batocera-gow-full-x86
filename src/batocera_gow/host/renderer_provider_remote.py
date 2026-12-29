"""Fixed read-only provider operations under the existing authorized SSH owner."""

import errno
import json
import os
import re
import select
import stat
import time
from pathlib import Path
from typing import Protocol

from batocera_gow.runtime.diagnostics.emulators.renderer.contract import (
    ProviderError,
    integer,
    provider_failure,
    record,
    rows,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.devices import (
    provider_prerequisites,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.namespace import SourceView
from batocera_gow.runtime.diagnostics.emulators.renderer.observation import (
    ProviderCollector,
    collect_bracket,
)

_PRIVATE_MODE = 0o600
PROVIDER_ACTOR_FILE = "duckstation-provider-actor.json"
MAX_PROVIDER_ACTOR_BYTES = 64 * 1024
PROVIDER_UNAVAILABLE_REASONS = frozenset(
    {"render-device-missing", "injected-source-missing"}
)


class ProviderOperations(Protocol):
    """Existing authenticated native helper, never an arbitrary root command API."""

    request: dict[str, object]
    deadline: float

    def remaining(self) -> float:
        """Borrow the existing absolute request budget."""
        ...

    def docker(self, *args: str) -> str:
        """Run only this adapter's fixed Docker observation vectors."""
        ...

    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        """Revalidate exact image/token/home for the selected immutable container."""
        ...

    def verified_image(self) -> dict[str, object]:
        """Require the already selected immutable image/build contract."""
        ...


class ProviderState(Protocol):
    """Pinned allocation whose private evidence directory exists before creation."""

    def checked(self, pin: dict[str, object]) -> int:
        """Return a checked home descriptor, owned by the caller."""
        ...

    def checked_evidence(self, home: int, pin: dict[str, object]) -> int:
        """Return the exact allocated evidence directory relative to that home."""
        ...


def _text(value: object) -> str:
    if not isinstance(value, str) or not value:
        message = "Provider target identity is unavailable"
        raise ProviderError(message)
    return value


def _source(operations: ProviderOperations) -> tuple[SourceView, dict[str, object]]:
    wolf_id = _text(operations.request.get("wolf_container"))
    inspected = rows(json.loads(operations.docker("inspect", wolf_id)))
    if len(inspected) != 1:
        message = "Selected provider Wolf identity is ambiguous"
        raise ProviderError(message)
    wolf = record(inspected[0])
    if record(wolf.get("State")).get("Running") is not True:
        message = "Selected provider Wolf is not running"
        raise ProviderError(message)
    environment = rows(record(wolf.get("Config")).get("Env"))
    values = [
        entry.split("=", 1)[1]
        for entry in environment
        if isinstance(entry, str) and entry.startswith("NVIDIA_DRIVER_VOLUME_NAME=")
    ]
    if len(values) != 1 or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", values[0]
    ):
        message = "Selected injected provider volume is unavailable"
        raise ProviderError(message)
    volumes = rows(json.loads(operations.docker("volume", "inspect", values[0])))
    if len(volumes) != 1:
        message = "Selected injected provider source is ambiguous"
        raise ProviderError(message)
    volume = record(volumes[0])
    if volume.get("Name") != values[0]:
        message = "Selected injected provider volume identity differs"
        raise ProviderError(message)
    return (
        SourceView(
            source=Path(_text(volume.get("Mountpoint"))), destination="/usr/nvidia"
        ),
        wolf,
    )


def provider_preflight(operations: ProviderOperations) -> dict[str, object]:
    """Refuse known unavailable GPU/source/proc prerequisites before any action."""
    source, wolf = _source(operations)
    render_node = Path(_text(operations.request.get("render_node")))
    if not all(
        path.is_absolute() and ".." not in path.parts
        for path in (render_node, source.source)
    ):
        message = "Provider prerequisite path is not absolute and canonical"
        raise ProviderError(message)
    try:
        prerequisites = provider_prerequisites(
            render_node=render_node, sources=(source,)
        )
    except FileNotFoundError as error:
        if error.errno != errno.ENOENT:
            raise
        if error.filename == str(render_node):
            reason = "render-device-missing"
        elif error.filename == str(source.source):
            reason = "injected-source-missing"
        else:
            raise
        return {
            "status": "unavailable",
            "reason": reason,
            "failure": provider_failure("provider-prerequisites", error),
        }
    operations.remaining()
    socket_path = Path(_text(operations.request.get("api_socket")))
    mounts = [record(item) for item in rows(wolf.get("Mounts"))]
    matching = [
        mount
        for mount in mounts
        if socket_path.is_relative_to(_text(mount.get("Destination")))
    ]
    if not matching:
        message = "Selected provider Wolf socket backing is unavailable"
        raise ProviderError(message)
    mount = max(matching, key=lambda item: len(_text(item.get("Destination"))))
    backing = Path(_text(mount.get("Source"))) / socket_path.relative_to(
        _text(mount.get("Destination"))
    )
    socket_info = backing.stat()
    if not stat.S_ISSOCK(socket_info.st_mode):
        message = "Selected provider Wolf endpoint is not a Unix socket"
        raise ProviderError(message)
    return {
        "status": "available",
        **prerequisites,
        "wolf": {
            "id": wolf.get("Id"),
            "started_at": record(wolf.get("State")).get("StartedAt"),
            "running": True,
        },
        "socket": {
            "source": str(backing),
            "destination": str(socket_path),
            "identity": [socket_info.st_dev, socket_info.st_ino],
            "uid": socket_info.st_uid,
            "gid": socket_info.st_gid,
            "observation": "socket-metadata-not-API-health",
        },
    }


def _receipt(directory: int) -> dict[str, object] | None:
    try:
        descriptor = os.open(
            PROVIDER_ACTOR_FILE,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(descriptor)
        if (
            not stat.S_ISREG(info.st_mode)
            or stat.S_IMODE(info.st_mode) != _PRIVATE_MODE
            or info.st_size > MAX_PROVIDER_ACTOR_BYTES
        ):
            message = "Unsafe provider actor publication"
            raise ProviderError(message)
        data = os.read(descriptor, MAX_PROVIDER_ACTOR_BYTES + 1)
        if len(data) > MAX_PROVIDER_ACTOR_BYTES:
            message = "Provider actor publication exceeds bound"
            raise ProviderError(message)
        return record(json.loads(data))
    finally:
        os.close(descriptor)


def _wait_container(operations: ProviderOperations, token: str) -> dict[str, object]:
    """Discover only this allocation owner and admit one exact live container."""
    container: dict[str, object] | None = None
    while operations.remaining() > 0:
        ids = operations.docker(
            "ps",
            "--all",
            "--quiet",
            "--no-trunc",
            "--filter",
            "label=io.gow.integration.owner=" + token,
        ).split()
        if len(ids) > 1:
            message = "Provider allocation has ambiguous owned containers"
            raise ProviderError(message)
        if ids:
            if not re.fullmatch(r"[0-9a-f]{64}", ids[0]):
                message = "Provider owned container ID is malformed"
                raise ProviderError(message)
            operations.request["container_id"] = ids[0]
            container = operations.owned_container()
            if record(container.get("State")).get("Running") is True:
                break
        time.sleep(min(0.05, operations.remaining()))
    if container is None:
        message = "Provider never observed the owned container"
        raise ProviderError(message)
    return container


def _wait_actor(
    operations: ProviderOperations, evidence: int, init_fd: int
) -> dict[str, object]:
    """Do not wait for a publication after the original owned init has exited."""
    receipt: dict[str, object] | None = None
    while operations.remaining() > 0:
        if select.select([init_fd], [], [], 0)[0]:
            message = "Provider owned init exited before actor publication"
            raise ProcessLookupError(message)
        receipt = _receipt(evidence)
        if receipt is not None:
            break
        time.sleep(min(0.025, operations.remaining()))
    if receipt is None:
        message = "Provider missed the original game actor publication"
        raise ProviderError(message)
    return receipt


def _pin_container_init(
    *,
    operations: ProviderOperations,
    container: dict[str, object],
    source: SourceView,
) -> tuple[int, int, int]:
    """Bind selected injection and private init lifetime before actor discovery."""
    host_config = record(container.get("HostConfig"))
    if host_config.get("Privileged") is not False or host_config.get("PidMode") not in (
        "",
        "private",
    ):
        message = (
            "Provider observation requires the original "
            "unprivileged private PID namespace"
        )
        raise ProviderError(message)
    mounts = [record(item) for item in rows(container.get("Mounts"))]
    selected = [
        mount for mount in mounts if mount.get("Destination") == source.destination
    ]
    if (
        len(selected) != 1
        or selected[0].get("Type") != "volume"
        or selected[0].get("Source") != str(source.source)
    ):
        message = "Provider actor mount differs from selected injection source"
        raise ProviderError(message)
    init_pid = integer(record(container.get("State")).get("Pid"), minimum=1)
    proc = Path(f"/proc/{init_pid}/stat").read_text(encoding="utf-8")
    init_start = int(proc[proc.rindex(")") + 2 :].split()[19])
    init_fd = os.pidfd_open(init_pid)
    try:
        original_namespace = Path(f"/proc/{init_pid}/ns/pid").stat()
        host_namespace = Path("/proc/self/ns/pid").stat()
        if (original_namespace.st_dev, original_namespace.st_ino) == (
            host_namespace.st_dev,
            host_namespace.st_ino,
        ):
            message = "Provider owned init unexpectedly uses the host PID namespace"
            raise ProviderError(message)  # noqa: TRY301 - close the original init pidfd on refused admission.
        current_container = operations.owned_container()
        if record(current_container.get("State")).get("Pid") != init_pid:
            message = "Provider original container init changed while pinning"
            raise ProviderError(message)  # noqa: TRY301 - close the original init pidfd on refused admission.
    except BaseException:
        os.close(init_fd)
        raise
    return init_pid, init_start, init_fd


def observe_provider(
    operations: ProviderOperations, state: ProviderState, pin: dict[str, object]
) -> dict[str, object]:
    """Observe one exact owned game through a foreground bounded SSH request.

    This function never creates containers, grants input, changes a lease, waits
    for an application ACK or signals an actor. The request starts after owned
    allocation, before ordinary creation. Missing target coverage is not success.
    """
    token = _text(operations.request.get("token"))
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", token):
        message = "Provider allocation owner is invalid"
        raise ProviderError(message)
    home = state.checked(pin)
    evidence: int | None = None
    collector: ProviderCollector | None = None
    init_fd: int | None = None
    result: dict[str, object] = {"schema": 1, "status": "failed", "coverage": "missed"}
    try:
        evidence = state.checked_evidence(home, pin)
        source, _wolf = _source(operations)
        prerequisites = provider_prerequisites(
            render_node=Path(_text(operations.request.get("render_node"))),
            sources=(source,),
        )
        operations.verified_image()
        container = _wait_container(operations, token)
        init_pid, init_start, init_fd = _pin_container_init(
            operations=operations,
            container=container,
            source=source,
        )
        receipt = _wait_actor(operations=operations, evidence=evidence, init_fd=init_fd)
        collector = ProviderCollector(
            init_pid=init_pid, init_start=init_start, receipt=receipt, sources=(source,)
        )
        result = collect_bracket(
            collector=collector,
            boundary=Path(f"/proc/self/fd/{evidence}/emulator-before-chord.json"),
            deadline=operations.deadline,
        )
        result["context"] = {
            "case_id": operations.request.get("case_id"),
            "token": token,
            "container_id": container.get("Id"),
            "image": container.get("Image"),
            "build_id": operations.request.get("build_id"),
            "init_pid": init_pid,
            "init_start": init_start,
        }
        selected_device = record(prerequisites["device"])
        result["selected_device"] = [
            selected_device["major"],
            selected_device["minor"],
        ]
        result["source_roots"] = prerequisites["sources"]
        current = operations.owned_container(allow_absent=True)
        if current and current.get("Id") != container.get("Id"):
            message = "Provider owned container lifetime changed"
            raise ProviderError(message)
    except (OSError, RuntimeError, ValueError) as error:
        result.update(
            status="failed",
            coverage="missed"
            if isinstance(error, ProcessLookupError)
            else "unavailable",
        )
        result["failure"] = provider_failure("observe-provider", error)
    finally:
        if init_fd is not None:
            os.close(init_fd)
        if collector is not None:
            collector.close()
        if evidence is not None:
            os.close(evidence)
        os.close(home)
    return result
