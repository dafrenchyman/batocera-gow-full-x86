"""Observe proc actors, their original lifetimes and local loop backing files."""

import errno
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.output.mounts import (
    Mount,
    check_proc_inventory,
    decode_path,
    parse_mountinfo,
    scan_mounts,
)
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.output.visibility import (
    ReferenceVisibilityError,
    visibility_error,
)

_MAPPING_HEADER_FIELDS = 5
_PROC_START_FIELD = 19
_MAX_VISIBILITY_EVENTS = 64


def _read_text(path: Path, operation: str) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError as error:
        raise visibility_error(operation, error, path=path) from error


def _read_link(path: Path, operation: str) -> str | None:
    try:
        return str(path.readlink())
    except FileNotFoundError:
        # Kernel threads have no executable/cwd, and descriptors may close
        # between listing and readlink. Neither is a permission failure.
        return None
    except OSError as error:
        raise visibility_error(operation, error, path=path) from error


def _scan_arguments(matches: ReferenceMatches, process: Path, cwd: str | None) -> None:
    try:
        arguments = (process / "cmdline").read_bytes().split(b"\0")
    except OSError as error:
        operation = "process argument visibility"
        raise visibility_error(operation, error, path=process / "cmdline") from error
    for argument in arguments:
        value = os.fsdecode(argument)
        if not value:
            continue
        # Accept a direct pathname or --option=pathname. Never parse a shell
        # program or expose the command line in diagnostics.
        if value.startswith("-"):
            _, separator, value = value.partition("=")
            if not separator:
                continue
        path = Path(value)
        if not path.is_absolute():
            if cwd is None:
                continue
            path = Path(cwd) / path
        matches.add(str(path), f"process {process.name} argument")


def _scan_open_files(
    matches: ReferenceMatches, process: Path, *, mappings: bool = True
) -> None:
    pid = process.name
    try:
        # Materializing closes scandir before inspecting this process's fds.
        descriptors = tuple((process / "fd").iterdir())
    except OSError as error:
        operation = "process descriptor visibility"
        raise visibility_error(operation, error, path=process / "fd") from error
    for descriptor in descriptors:
        reference = _read_link(descriptor, "process descriptor visibility")
        if reference is not None:
            matches.add_descriptor(
                process=process, descriptor=descriptor, reference=reference
            )
    if not mappings:
        return
    text = _read_text(process / "maps", "process mapping visibility")
    for line in text.splitlines():
        fields = line.split(maxsplit=_MAPPING_HEADER_FIELDS)
        if len(fields) < _MAPPING_HEADER_FIELDS:
            operation = "invalid process mapping visibility"
            raise ReferenceVisibilityError(operation)
        if len(fields) > _MAPPING_HEADER_FIELDS:
            matches.add(
                decode_path(fields[_MAPPING_HEADER_FIELDS]),
                f"process {pid} mapping",
                canonical=True,
            )


def _scan_process(
    matches: ReferenceMatches,
    process: Path,
    host_mounts: Mapping[str, list[Mount]],
    seen_namespaces: set[tuple[str, str | None]],
    *,
    thread: bool = False,
) -> None:
    pid = process.name
    matches.process = process
    cwd: str | None = None
    process_root: str | None = None
    for name in ("cwd", "exe", "root"):
        reference = _read_link(process / name, "process link visibility")
        if name == "cwd":
            cwd = reference
        if name == "root":
            process_root = reference
        if reference is not None:
            matches.add(reference, f"process {pid} {name}", canonical=True)
    # A Linux thread group necessarily shares CLONE_VM, including mappings and
    # argument memory. Descriptor tables and filesystem roots can be unshared.
    _scan_open_files(matches, process, mappings=not thread)
    if not thread:
        _scan_arguments(matches, process, cwd)
    namespace = _read_link(process / "ns/mnt", "mount namespace visibility")
    namespace_key = (namespace, process_root)
    if namespace is None or namespace_key not in seen_namespaces:
        scan_mounts(
            matches,
            _read_text(process / "mountinfo", "mount visibility"),
            pid,
            host_mounts,
        )
        if namespace is not None:
            # Chroot changes the visible mountinfo even within one namespace.
            seen_namespaces.add((namespace, process_root))


def _process_identity(process: Path) -> tuple[int, int, int]:
    """Observe the proc directory and kernel start epoch, not just its number."""
    try:
        info = process.stat()
    except OSError as error:
        operation = "process state visibility"
        raise visibility_error(operation, error, path=process) from error
    if not stat.S_ISDIR(info.st_mode):
        operation = "process state visibility"
        raise ReferenceVisibilityError(operation)
    text = _read_text(process / "stat", "process state visibility")
    _, closer, fields = text.rpartition(")")
    state = fields.split()
    if (
        not closer
        or len(state) <= _PROC_START_FIELD
        or not state[_PROC_START_FIELD].isdecimal()
    ):
        operation = "process state visibility"
        raise ReferenceVisibilityError(operation)
    return info.st_dev, info.st_ino, int(state[_PROC_START_FIELD])


def _recheck_process_identity(
    process: Path, error: ReferenceVisibilityError
) -> tuple[int, int, int] | None:
    """Discharge only a proc-scoped failure followed by fresh directory absence."""
    cause = error.__cause__
    try:
        return _process_identity(process)
    except ReferenceVisibilityError as followup:
        if isinstance(followup.__cause__, OSError) and followup.__cause__.errno in {
            errno.ENOENT,
            errno.ESRCH,
        }:
            try:
                process.stat()
            except FileNotFoundError:
                return None
            except OSError:
                pass
        # Preserve the first syscall failure if disappearance cannot be proved.
        raise error from cause


def _process_disappeared(
    process: Path,
    error: ReferenceVisibilityError,
    original: tuple[int, int, int] | None,
) -> bool:
    cause = error.__cause__
    if not isinstance(cause, OSError) or error.path is None:
        return False
    # ESRCH is meaningful here only at this observed proc actor's I/O boundary.
    # An unrelated filesystem failure, permission error or live replacement is
    # never evidence that the actor released its references.
    if not error.path.is_relative_to(process):
        return False
    missing = cause.errno in {errno.ENOENT, errno.ESRCH}
    released_namespace = cause.errno == errno.EINVAL and error.operation.startswith(
        "mount visibility"
    )
    if not missing and not released_namespace:
        return False
    current = _recheck_process_identity(process, error)
    if current is None:
        return True
    if original is None or current != original or not released_namespace:
        return False
    # Linux returns EINVAL after an exited task has released its nsproxy.
    try:
        text = _read_text(process / "stat", "process state visibility")
    except ReferenceVisibilityError:
        raise error from cause
    _, closer, fields = text.rpartition(")")
    state = fields.split()
    return bool(closer and state and state[0] in {"Z", "X", "x"})


def _record_disappearance(
    matches: ReferenceMatches,
    process: Path,
    error: ReferenceVisibilityError,
    original: tuple[int, int, int] | None,
) -> bool:
    if error.process is None:
        error.process = process
        error.original_identity = original
    if not _process_disappeared(process, error, original):
        return False
    if len(matches.visibility_events) >= _MAX_VISIBILITY_EVENTS:
        return False
    matches.visibility_events.append(
        {
            **error.private_facts(),
            "disappeared_process": str(process)[:4096],
            "disappeared_identity": list(original) if original is not None else None,
            "disposition": "disappeared",
        }
    )
    return True


def _require_process_identity(process: Path, expected: tuple[int, int, int]) -> None:
    """Refuse a live replacement while preserving the original visibility reason."""
    if _process_identity(process) != expected:
        operation = "process identity changed"
        raise ReferenceVisibilityError(operation)


def _scan_process_family(
    matches: ReferenceMatches,
    process: Path,
    host_mounts: Mapping[str, list[Mount]],
    seen_namespaces: set[tuple[str, str | None]],
) -> None:
    original: tuple[int, int, int] | None = None
    try:
        original = _process_identity(process)
        _scan_process(matches, process, host_mounts, seen_namespaces)
        try:
            tasks = tuple((process / "task").iterdir())
        except OSError as error:
            operation = "thread inventory visibility"
            raise visibility_error(operation, error, path=process / "task") from error
        # A thread may unshare its filesystem, FD table or mount namespace.
        for task in tasks:
            if not task.name.isdecimal() or task.name == process.name:
                continue
            task_identity: tuple[int, int, int] | None = None
            try:
                task_identity = _process_identity(task)
                _scan_process(matches, task, host_mounts, seen_namespaces, thread=True)
                _require_process_identity(task, task_identity)
            except ReferenceVisibilityError as error:
                if not _record_disappearance(matches, task, error, task_identity):
                    raise
        _require_process_identity(process, original)
    except ReferenceVisibilityError as error:
        if not _record_disappearance(matches, process, error, original):
            raise


def _scan_loops(matches: ReferenceMatches, sys_root: Path) -> None:
    try:
        devices = tuple((sys_root / "block").iterdir())
    except OSError as error:
        operation = "loop device inventory visibility"
        raise visibility_error(operation, error) from error
    for device in devices:
        if re.fullmatch(r"loop[0-9]+", device.name) is None:
            continue
        backing = device / "loop/backing_file"
        try:
            value = backing.read_text(
                encoding="utf-8", errors="surrogateescape"
            ).strip()
        except FileNotFoundError:
            # Unconfigured loop devices have no loop/backing_file attribute.
            continue
        except OSError as error:
            operation = "loop backing visibility"
            raise visibility_error(operation, error) from error
        if value:
            matches.add(
                "/" + decode_path(value).lstrip("/"),
                f"loop device {device.name}",
                canonical=True,
            )


def scan_local(matches: ReferenceMatches, proc_root: Path, sys_root: Path) -> None:
    """Inspect bounded local proc/sys uses, without locks, queries or mutation.

    Mutates only the supplied in-memory matches. Incomplete visibility raises
    ReferenceVisibilityError; it is never interpreted as proof of non-use here.
    """
    host_mounts: dict[str, list[Mount]] = {}
    host_rows = parse_mountinfo(
        _read_text(proc_root / "self/mountinfo", "host mount visibility")
    )
    check_proc_inventory(proc_root, host_rows)
    for mount in host_rows:
        host_mounts.setdefault(mount[0], []).append(mount)
    if not host_mounts:
        operation = "empty host mount visibility"
        raise ReferenceVisibilityError(operation)
    try:
        processes = sorted(
            (path for path in proc_root.iterdir() if path.name.isdecimal()),
            key=lambda path: int(path.name),
        )
    except OSError as error:
        operation = "process inventory visibility"
        raise visibility_error(operation, error) from error
    if not processes:
        operation = "empty process inventory"
        raise ReferenceVisibilityError(operation)
    seen_namespaces: set[tuple[str, str | None]] = set()
    for process in processes:
        _scan_process_family(matches, process, host_mounts, seen_namespaces)
    _scan_loops(matches, sys_root)
