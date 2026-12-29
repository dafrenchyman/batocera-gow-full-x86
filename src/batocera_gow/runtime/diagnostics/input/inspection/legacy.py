"""Root-published transport readiness and pinned legacy Worker inspection."""

import contextlib
import json
import os
import stat
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    approved_process_ids,
)
from batocera_gow.runtime.diagnostics.input.inspection.processes import (
    keyboard_process_identity,
)
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.input.admission import DiagnosticError, object_value
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import (
    INPUT_DEVICE_MAJOR,
    final_input_descriptors,
    node_identity,
)
from batocera_gow.runtime.input.worker.authority import open_authority
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

_MAX_TRANSPORT_ENVIRONMENT = 65536


def transport_ready(path: Path) -> dict[str, object] | None:
    """Require a ready worker and exactly one pinned final stock source.

    Missing status or incomplete readiness returns None. Unsafe ownership,
    writable/nonregular status, failed transport or inconsistent final-source
    identities raise DiagnosticError. This reads evidence only; it neither
    authorizes input nor proves a process is still alive.
    """
    try:
        info = path.lstat()
        status = object_value(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_mode & 0o022
        or status.get("error")
    ):
        message = "Unsafe or failed transport status"
        raise DiagnosticError(message)
    sources = status.get("sources")
    if not isinstance(sources, list):
        message = "Transport sources missing"
        raise DiagnosticError(message)
    finals: list[dict[str, object]] = []
    for source in sources:
        record = object_value(source)
        if record.get("name") == "batocera hotkeys":
            finals.append(record)
    if (
        status.get("ready") is not True
        or status.get("worker_connected") is not True
        or not finals
    ):
        return None
    approved = status.get("approved_process_ids")
    if (
        len(finals) != 1
        or finals[0].get("role") != "final"
        or not all(
            finals[0].get(k) is not None for k in ("source_pid", "sysname", "node")
        )
        or not isinstance(approved, list)
    ):
        message = "Final source identity/approved process ancestry is not pinned"
        raise DiagnosticError(message)
    return {
        "ready": True,
        "worker_connected": True,
        "final": finals[0],
        "app_uid": status.get("app_uid"),
        "pid": status.get("pid"),
        "start": status.get("start"),
        "approved_process_ids": approved,
    }


def _legacy_transport_roots(
    status: dict[str, object],
) -> tuple[int, int, dict[str, object]]:
    """Resolve only root-approved legacy Worker and final-creator identities."""
    worker_pid = status.get("worker_pid")
    sources = status.get("sources")
    if (
        type(worker_pid) is not int
        or worker_pid <= 1
        or not isinstance(sources, list)
        or len(sources) != 1
        or ImageSelection.load(RUNTIME_ROOT / "image-selection.json").display_backend
        != "xwayland-openbox"
    ):
        message = "Legacy transport Worker/final identity missing"
        raise DiagnosticError(message)
    source = object_value(sources[0])
    creator_pid = source.get("source_pid")
    if (
        type(creator_pid) is not int
        or creator_pid <= 1
        or creator_pid not in approved_process_ids(status)
    ):
        message = "Legacy transport final creator missing"
        raise DiagnosticError(message)
    return worker_pid, creator_pid, source


def _legacy_final_reader(
    worker: OwnedProcess, creator: OwnedProcess, source: dict[str, object]
) -> tuple[Path, os.stat_result, list[int]]:
    """Observe the sole final reader without changing its device or lifetime."""
    node = Path(str(source.get("node")))
    info = node.stat()
    if (
        not stat.S_ISCHR(info.st_mode)
        or os.major(info.st_rdev) != INPUT_DEVICE_MAJOR
        or source.get("role") != "final"
        or source.get("name") != "batocera hotkeys"
    ):
        message = "Legacy transport final node differs"
        raise DiagnosticError(message)
    try:
        descriptors = final_input_descriptors(worker.pid, info)
    except RuntimeError as error:
        message = "Legacy transport Worker final reader differs"
        raise DiagnosticError(message) from error
    if len(descriptors) != 1 or not worker.valid() or not creator.valid():
        message = "Legacy transport Worker final reader differs"
        raise DiagnosticError(message)
    return node, info, descriptors


def _legacy_worker_mode(worker_pid: int) -> ProducerMode:
    """Read producer operands from the bounded live Worker environment."""
    with Path(f"/proc/{worker_pid}/environ").open("rb") as stream:
        raw_environment = stream.read(_MAX_TRANSPORT_ENVIRONMENT + 1)
    if len(raw_environment) > _MAX_TRANSPORT_ENVIRONMENT:
        message = "Legacy transport Worker environment exceeds bound"
        raise DiagnosticError(message)
    environment: dict[str, str] = {}
    for item in raw_environment.split(b"\0"):
        if b"=" in item:
            key, value = item.decode("utf-8").split("=", 1)
            environment[key] = value
    return ProducerMode.from_environment(environment)


def _legacy_authority_reader(
    status: dict[str, object],
    *,
    worker_pid: int,
    uid: int,
    gid: int,
    handles: contextlib.ExitStack,
) -> None:
    """Retain the root-selected cookie and verify the ready Worker's sole reader."""
    # Worker opens this cookie before ready, without startup DISPLAY/XAUTHORITY.
    try:
        authority = open_authority(uid, gid)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        message = "Legacy transport Worker display is unauthenticated"
        raise DiagnosticError(message) from error
    handles.callback(os.close, authority)
    cookie = os.fstat(authority)
    authority_readers: list[int] = []
    for descriptor in Path(f"/proc/{worker_pid}/fd").iterdir():
        try:
            observed = descriptor.stat()
        except FileNotFoundError:
            continue
        if (observed.st_dev, observed.st_ino) == (cookie.st_dev, cookie.st_ino):
            authority_readers.append(int(descriptor.name))
    if status.get("worker_connected") is not True or len(authority_readers) != 1:
        message = "Legacy transport Worker display is unauthenticated"
        raise DiagnosticError(message)


def legacy_transport_inspection(
    status: dict[str, object],
    credentials: list[dict[str, object]],
    *,
    uid: int,
    gid: int,
) -> dict[str, object]:
    """Observe the legacy Worker's sole final reader during explicit inspection.

    Root-published process pins are checked against live pidfds. This bounded
    diagnostic observation does not add scans to the ordinary Broker loop.
    """
    worker_pid, creator_pid, source = _legacy_transport_roots(status)
    with contextlib.ExitStack() as handles:
        worker = OwnedProcess(worker_pid)
        handles.callback(worker.close)
        creator = OwnedProcess(creator_pid)
        handles.callback(creator.close)
        credential = next(
            (row for row in credentials if row.get("pid") == worker_pid), {}
        )
        if worker.start != status.get("worker_start") or not credential:
            message = "Legacy transport Worker lifetime differs"
            raise DiagnosticError(message)
        node, info, descriptors = _legacy_final_reader(
            worker=worker, creator=creator, source=source
        )
        mode = _legacy_worker_mode(worker_pid)
        _legacy_authority_reader(
            status,
            worker_pid=worker_pid,
            uid=uid,
            gid=gid,
            handles=handles,
        )
        worker_identity = keyboard_process_identity(worker_pid)
        if (
            not worker.valid()
            or worker_identity["start"] != worker.start
            or worker_identity["parent"] != worker.parent
            or not creator.valid()
            or node_identity(node.stat()) != node_identity(info)
        ):
            message = "Legacy transport process changed during inspection"
            raise DiagnosticError(message)
        return {
            **status,
            "worker": worker_identity,
            "input_fds": descriptors,
            "final_source_start": creator.start,
            "receiver_ancestor": status.get("pid"),
            "producer": {
                "width": mode.width,
                "height": mode.height,
                "refresh": mode.refresh,
            },
            "display": ":0",
        }
