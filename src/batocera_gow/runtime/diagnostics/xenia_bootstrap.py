"""Failure-only stock installer operands from the original launcher's tree.

Never read pipes or environments, or search outside admitted children. Only a
unique setup leaf's bounded argv/executable may cross the private-file boundary.
This runs inside the existing ten-second screenshot child, before owned teardown.
"""

import base64
import contextlib
import errno
import os
import re
import stat
import time
from pathlib import Path

from batocera_gow.runtime.input_transport import OwnedProcess, process_stat
from batocera_gow.runtime.resources import publish_json

_MAX_BYTES = 4096
_MAX_ACTORS = 64
_MAX_TASKS = 64
_MAX_LOG_TAIL = 65536
_TOKENS = frozenset(
    {
        "emulatorlauncher",
        "winetricks",
        "wine",
        "wine64",
        "wineserver",
        "wineboot.exe",
        "services.exe",
        "winedevice.exe",
        "rundll32.exe",
        "msiexec.exe",
        "vc_redist.x64.exe",
        "vc_redist.x86.exe",
        "cabextract",
        "wget",
        "curl",
        "xenia_canary.exe",
    }
)
# Native admission already pins /userdata to this real disposable-home directory.
_USERDATA = Path("/home/retro/userdata")
_CACHE_RELATIVE = Path("system/.cache/winetricks/vcrun2022")
# Stock43 copies the portable Canary PE here; upstream's default app name is xenia.
# A missing file does not prove that this fork uses the upstream default.
_XENIA_LOG_RELATIVE = Path("system/wine-bottles/xbox360/xenia-canary/xenia.log")


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        value = stream.read(_MAX_BYTES + 1)
    if len(value) > _MAX_BYTES:
        msg = "Bootstrap operand overflow"
        raise OverflowError(msg)
    return value


def _error(
    error: OSError | ValueError | RuntimeError | OverflowError,
) -> dict[str, object]:
    return {"class": type(error).__name__, "errno": getattr(error, "errno", None)}


def _parent_directory(path: Path, handles: contextlib.ExitStack) -> int:
    """Pin fixed components without following intermediate directory symlinks."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    descriptor = os.open(path.anchor, flags)
    handles.callback(os.close, descriptor)
    for component in path.parts[1:-1]:
        descriptor = os.open(component, flags, dir_fd=descriptor)
        handles.callback(os.close, descriptor)
    return descriptor


def _cache_stat(path: Path) -> os.stat_result:
    """Pin each fixed directory without following intermediate cache symlinks."""
    with contextlib.ExitStack() as handles:
        descriptor = _parent_directory(path, handles)
        return os.stat(path.name, dir_fd=descriptor, follow_symlinks=False)


def _metadata(path: Path) -> dict[str, object]:
    """Return metadata without following cache symlinks or exporting their targets."""
    try:
        value = _cache_stat(path)
    except OSError as error:
        return {
            "status": "missing" if isinstance(error, FileNotFoundError) else "unknown",
            "error": _error(error),
        }
    return {
        "status": "observed",
        "device": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "uid": value.st_uid,
        "gid": value.st_gid,
        "size": value.st_size,
        "mtime_ns": value.st_mtime_ns,
    }


def _log_metadata(value: os.stat_result) -> dict[str, int]:
    return {
        "device": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "uid": value.st_uid,
        "gid": value.st_gid,
        "nlink": value.st_nlink,
        "size": value.st_size,
        "mtime_ns": value.st_mtime_ns,
        "ctime_ns": value.st_ctime_ns,
    }


def _log_sample(
    *, descriptor: int, parent: int, name: str
) -> tuple[dict[str, object], list[dict[str, object]]]:
    before = os.fstat(descriptor)
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.getuid()
        or before.st_nlink != 1
        or before.st_mode & 0o022
    ):
        msg = "Default Canary log ownership or type differs"
        raise ValueError(msg)
    clipped = before.st_size > _MAX_LOG_TAIL
    regions = (
        [
            (0, _MAX_LOG_TAIL // 2),
            (before.st_size - _MAX_LOG_TAIL // 2, _MAX_LOG_TAIL // 2),
        ]
        if clipped
        else [(0, min(before.st_size, _MAX_LOG_TAIL))]
    )
    segments: list[dict[str, object]] = []
    read_bytes = 0
    for offset, count in regions:
        data = os.pread(descriptor, count, offset)
        read_bytes += len(data)
        segments.append(
            {
                "offset": offset,
                "bytes": len(data),
                "content_base64": base64.b64encode(data).decode("ascii"),
            }
        )
    after = os.fstat(descriptor)
    named_error: dict[str, object] | None = None
    try:
        named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except OSError as error:
        named = None
        named_error = _error(error)
        named_status = "missing" if isinstance(error, FileNotFoundError) else "unknown"
    else:
        named_status = "observed"
    stable = (
        _log_metadata(before) == _log_metadata(after)
        and named is not None
        and (named.st_dev, named.st_ino) == (before.st_dev, before.st_ino)
        and read_bytes == min(before.st_size, _MAX_LOG_TAIL)
    )
    summary: dict[str, object] = {
        "status": "changed"
        if not stable
        else "partial-head-tail"
        if clipped
        else "observed",
        "before": _log_metadata(before),
        "after": _log_metadata(after),
        "named_status": named_status,
        "named_error": named_error,
        "clipped": clipped,
        "gap_bytes": max(0, before.st_size - _MAX_LOG_TAIL),
        "read_bytes": read_bytes,
        "segments": [
            {"offset": offset, "requested_bytes": count} for offset, count in regions
        ],
    }
    return summary, segments


def _retain_default_log(*, directory: Path, path: Path) -> dict[str, object]:
    """Keep actual bounded bytes in the existing private artifact boundary only."""
    result: dict[str, object] = {
        "status": "unknown",
        "fixed_default_only": True,
        "private_bytes_in_summary": False,
    }
    try:
        with contextlib.ExitStack() as handles:
            parent = _parent_directory(path, handles)
            descriptor = os.open(
                path.name,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                dir_fd=parent,
            )
            handles.callback(os.close, descriptor)
            summary, segments = _log_sample(
                descriptor=descriptor, parent=parent, name=path.name
            )
            result.update(summary)
            name = "xenia-failure-log-private.json"
            publish_json(
                directory / name,
                {"schema": 1, "metadata": summary, "segments": segments},
            )
            result["private_artifact"] = name
    except (OSError, ValueError) as error:
        result["status"] = (
            "missing"
            if isinstance(error, FileNotFoundError)
            else "permission"
            if isinstance(error, PermissionError)
            else "unsafe-path"
            if isinstance(error, OSError)
            and error.errno in (errno.ELOOP, errno.ENOTDIR)
            else "refused"
        )
        result["error"] = _error(error)
    return result


def _descriptor(path: Path) -> dict[str, object]:
    target = str(path.readlink())
    if len(target) > _MAX_BYTES:
        msg = "Bootstrap descriptor target overflow"
        raise OverflowError(msg)
    value = path.stat()
    after = path.stat()
    if target != str(path.readlink()) or (
        value.st_dev,
        value.st_ino,
        value.st_mode,
    ) != (after.st_dev, after.st_ino, after.st_mode):
        msg = "Bootstrap descriptor changed"
        raise RuntimeError(msg)
    kind = (
        "pipe"
        if stat.S_ISFIFO(value.st_mode)
        else "socket"
        if stat.S_ISSOCK(value.st_mode)
        else "character"
        if stat.S_ISCHR(value.st_mode)
        else "regular"
        if stat.S_ISREG(value.st_mode)
        else "other"
    )
    # Numeric pipe identities join writers/readers without reading bytes.
    return {
        "status": "observed",
        "kind": kind,
        "device": value.st_dev,
        "inode": value.st_ino,
        "mode": value.st_mode,
        "link_kind": "pipe"
        if re.fullmatch(r"pipe:\[\d+\]", target)
        else "socket"
        if re.fullmatch(r"socket:\[\d+\]", target)
        else "other",
    }


def _stdio(root: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for number in range(3):
        row: dict[str, object] = {"fd": number, "status": "unknown"}
        rows.append(row)
        try:
            row.update(_descriptor(root / "fd" / str(number)))
        except (OSError, ValueError, RuntimeError, OverflowError) as error:
            row["error"] = _error(error)
    return rows


def _uid(root: Path) -> list[str]:
    return next(
        (
            line.split()[1:]
            for line in _read(root / "status").decode("ascii").splitlines()
            if line.startswith("Uid:")
        ),
        [],
    )


def _operands(pin: OwnedProcess) -> dict[str, object]:
    root = Path(f"/proc/{pin.pid}")
    before = (root / "exe").stat()
    credentials = _uid(root)
    if credentials != [str(os.getuid())] * 4:
        msg = "Bootstrap actor owner changed"
        raise RuntimeError(msg)
    fields = _read(root / "stat").rsplit(b")", 1)[1].split()
    arguments = _read(root / "cmdline").split(b"\0")
    tokens = sorted(
        {
            name
            for argument in arguments
            if (
                name := os.fsdecode(argument)
                .replace("\\", "/")
                .rsplit("/", 1)[-1]
                .lower()
            )
            in _TOKENS
        }
    )
    wait = _read(root / "wchan").decode("ascii").strip()
    stdio = _stdio(root)
    result: dict[str, object] = {
        "pid": pin.pid,
        "start": pin.start,
        "parent": pin.parent,
        "tokens": tokens,
        "state": fields[0].decode("ascii"),
        "wchan": wait if re.fullmatch(r"[A-Za-z0-9_]{1,64}", wait) else None,
        "stdio": stdio,
        "executable": {"device": before.st_dev, "inode": before.st_ino},
        "status": "complete"
        if all(row["status"] == "observed" for row in stdio)
        else "partial",
    }
    after = (root / "exe").stat()
    if (
        not pin.valid()
        or process_stat(pin.pid) != (pin.parent, pin.start)
        or _uid(root) != credentials
        or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
    ):
        msg = "Bootstrap actor pin changed"
        raise RuntimeError(msg)
    return result


def _validate(pin: OwnedProcess) -> None:
    if (
        not pin.valid()
        or process_stat(pin.pid) != (pin.parent, pin.start)
        or _uid(Path(f"/proc/{pin.pid}")) != [str(os.getuid())] * 4
    ):
        msg = "Bootstrap tree changed after observation"
        raise RuntimeError(msg)


def _launcher(
    *, identity: tuple[int, int], owner_pid: int, handles: contextlib.ExitStack
) -> OwnedProcess:
    root = OwnedProcess(identity[0])
    handles.callback(root.close)
    if root.start != identity[1] or root.parent != owner_pid:
        msg = "Original bootstrap launcher pin differs"
        raise RuntimeError(msg)
    _validate(root)
    return root


def _children(
    *, pin: OwnedProcess, pins: list[OwnedProcess], handles: contextlib.ExitStack
) -> None:
    task_root = Path(f"/proc/{pin.pid}/task")
    with os.scandir(task_root) as tasks:
        for index, task in enumerate(tasks):
            if index >= _MAX_TASKS:
                msg = "Bootstrap task overflow"
                raise OverflowError(msg)
            for text in _read(Path(task.path) / "children").split():
                pid = int(text)
                if any(value.pid == pid for value in pins):
                    continue
                if len(pins) >= _MAX_ACTORS:
                    msg = "Bootstrap actor overflow"
                    raise OverflowError(msg)
                child = OwnedProcess(pid, pin)
                handles.callback(child.close)
                pins.append(child)
    _validate(pin)


class _ChangedTreeError(RuntimeError):
    """A private leaf bracket no longer shares the originally observed tree."""


def _setup_chains(
    pins: list[OwnedProcess], rows: list[dict[str, object]]
) -> list[list[OwnedProcess]]:
    """Select observed leaves below winetricks, never by a global process search."""
    by_pid = {pin.pid: pin for pin in pins}
    by_row = {pin.pid: row for pin, row in zip(pins, rows, strict=True)}
    parents = {pin.parent for pin in pins}
    chains: list[list[OwnedProcess]] = []
    for pin in pins:
        if pin.pid in parents:
            continue
        chain = [pin]
        while chain[-1].parent in by_pid:
            chain.append(by_pid[chain[-1].parent])
        if any(
            isinstance(tokens := by_row[parent.pid].get("tokens"), list)
            and "winetricks" in tokens
            for parent in chain[1:]
        ):
            chains.append(list(reversed(chain)))
    return chains


def _identity(pin: OwnedProcess) -> dict[str, object]:
    """Bracket a pinned actor's numeric identity without exporting operand paths."""
    _validate(pin)
    root = Path(f"/proc/{pin.pid}")
    executable = (root / "exe").stat()
    namespaces = {
        name: {"device": value.st_dev, "inode": value.st_ino}
        for name in ("pid", "mnt")
        for value in [(root / "ns" / name).stat()]
    }
    _validate(pin)
    return {
        "pid": pin.pid,
        "start": pin.start,
        "parent": pin.parent,
        "uids": [int(value) for value in _uid(root)],
        "pidfd_live": True,
        "executable": {"device": executable.st_dev, "inode": executable.st_ino},
        "namespaces": namespaces,
    }


def _leaf_identity(pin: OwnedProcess) -> dict[str, object]:
    """Keep tree identity failures distinct from unavailable private operands."""
    try:
        return _identity(pin)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error


def _same_tree(pins: list[OwnedProcess], handles: contextlib.ExitStack) -> None:
    """Refuse newly observed descendants as well as stale original pins."""
    observed = list(pins)
    try:
        for pin in pins:
            _children(pin=pin, pins=observed, handles=handles)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error
    if len(observed) != len(pins):
        msg = "Bootstrap descendants changed during leaf observation"
        raise _ChangedTreeError(msg)


def _private_leaf_bytes(root: Path) -> tuple[bytes, bytes]:
    """Treat a vanished proc operand as tree change, never retained stale argv."""
    try:
        return os.fsencode((root / "exe").readlink()), _read(root / "cmdline")
    except (FileNotFoundError, ProcessLookupError) as error:
        raise _ChangedTreeError from error


def _leaf_operands(
    *,
    chain: list[OwnedProcess],
    pins: list[OwnedProcess],
    rows: list[dict[str, object]],
    cache: dict[str, dict[str, object]],
    handles: contextlib.ExitStack,
) -> tuple[dict[str, object], bytes, bytes]:
    """Read one admitted leaf between unchanged tree and identity observations."""
    leaf = chain[-1]
    _same_tree(pins, handles)
    before = [_leaf_identity(pin) for pin in chain]
    original = {pin.pid: row for pin, row in zip(pins, rows, strict=True)}
    if any(
        identity["executable"] != original[pin.pid]["executable"]
        for pin, identity in zip(chain, before, strict=True)
    ):
        msg = "Bootstrap executable changed since tree admission"
        raise _ChangedTreeError(msg)
    root = Path(f"/proc/{leaf.pid}")
    executable, argv = _private_leaf_bytes(root)
    if not argv or not argv.endswith(b"\0"):
        msg = "Bootstrap leaf command is incomplete"
        raise ValueError(msg)
    if len(executable) + len(argv) > _MAX_BYTES:
        msg = "Bootstrap private leaf operands overflow"
        raise OverflowError(msg)
    stdio = _stdio(root)
    if any(row["status"] != "observed" for row in stdio):
        _leaf_identity(leaf)
        msg = "Bootstrap leaf descriptors are inaccessible"
        raise RuntimeError(msg)
    after = [_leaf_identity(pin) for pin in chain]
    after_executable, after_argv = _private_leaf_bytes(root)
    if (
        before != after
        or executable != after_executable
        or argv != after_argv
        or stdio != _stdio(root)
    ):
        msg = "Bootstrap leaf operands changed"
        raise _ChangedTreeError(msg)
    _same_tree(pins, handles)
    try:
        for pin in pins:
            _validate(pin)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error
    stdin = stdio[0]
    matches = [
        name
        for name, value in cache.items()
        if stdin.get("kind") == "regular"
        and value.get("status") == "observed"
        and isinstance(mode := value.get("mode"), int)
        and stat.S_ISREG(mode)
        and (stdin["device"], stdin["inode"]) == (value["device"], value["inode"])
    ]
    return (
        {
            "status": "observed",
            "pid": leaf.pid,
            "before": before,
            "after": after,
            "argv_bytes": len(argv),
            "executable_bytes": len(executable),
            "stdio": stdio,
            "stdin_cache_matches": matches,
        },
        argv,
        executable,
    )


def _retain_setup_leaf(
    *,
    pins: list[OwnedProcess],
    rows: list[dict[str, object]],
    cache: dict[str, dict[str, object]],
    directory: Path,
    handles: contextlib.ExitStack,
) -> dict[str, object]:
    """Publish only a unique, unchanged setup leaf's bounded raw operands."""
    result: dict[str, object] = {
        "status": "unknown",
        "raw_argv_retained": False,
        "raw_executable_retained": False,
        "private_bytes_in_summary": False,
    }
    chains = _setup_chains(pins, rows)
    result["candidate_count"] = len(chains)
    if len(chains) != 1:
        return result
    try:
        metadata, argv, executable = _leaf_operands(
            chain=chains[0], pins=pins, rows=rows, cache=cache, handles=handles
        )
        name = "xenia-failure-setup-leaf-private.json"
        publish_json(
            directory / name,
            {
                "schema": 1,
                "metadata": metadata,
                "argv_nul_base64": base64.b64encode(argv).decode("ascii"),
                "executable_base64": base64.b64encode(executable).decode("ascii"),
            },
        )
        result.update(metadata)
        result.update(
            raw_argv_retained=True, raw_executable_retained=True, private_artifact=name
        )
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        if isinstance(error, _ChangedTreeError):
            result["tree_changed"] = True
        else:
            try:
                _same_tree(pins, handles)
                for pin in pins:
                    _leaf_identity(pin)
            except (OSError, ValueError, RuntimeError, OverflowError):
                result["tree_changed"] = True
        result["error"] = _error(error)
    return result


def _finish_snapshot(
    result: dict[str, object],
    leaf: dict[str, object],
    log: dict[str, object],
    errors: list[dict[str, object]],
    root: OwnedProcess,
) -> None:
    """Keep known tree observations independent of an inapplicable private leaf."""
    result["setup_leaf"] = leaf
    result["raw_argv_retained"] = leaf["raw_argv_retained"]
    if leaf["status"] != "observed":
        errors.append({"operand": "setup-leaf", "status": "unknown"})
    if leaf.get("tree_changed") is True:
        result["tree_status"] = "partial"
    result["xenia_log"] = log
    try:
        _validate(root)
    except (OSError, ValueError, RuntimeError, OverflowError) as error:
        raise _ChangedTreeError from error
    if log["status"] != "observed":
        errors.append({"operand": "xenia-log", "status": log["status"]})
    result["status"] = "complete" if not errors else "partial"


def snapshot(
    launcher: tuple[int, int],
    *,
    owner_pid: int,
    directory: Path,
    userdata: Path = _USERDATA,
) -> dict[str, object]:
    """Read bounded original-launcher descendants, preserving partial unknowns.

    Only direct children of each live admitted pin are considered. Each row is
    bracketed by parent/start/pidfd/executable/UID checks. Missing, inaccessible,
    changed and overflowing operands never become an inferred wait diagnosis.

    Only the fixed cache and Canary log paths under the admitted userdata root
    are checked. The caller supplies an absolute userdata path when using
    a separately owned root.
    """
    rows: list[dict[str, object]] = []
    errors: list[dict[str, object]] = []
    result: dict[str, object] = {
        "status": "partial",
        "tree_status": "unknown",
        "started": time.monotonic(),
        "actors": rows,
        "errors": errors,
        "cache": {},
        "raw_argv_retained": False,
        "pipe_bytes_read": False,
    }
    with contextlib.ExitStack() as handles:
        try:
            root = _launcher(identity=launcher, owner_pid=owner_pid, handles=handles)
            pins = [root]
            for pin in pins:
                try:
                    row = _operands(pin)
                    rows.append(row)
                    if row["status"] != "complete":
                        errors.append(
                            {"pid": pin.pid, "operand": "stdio", "status": "unknown"}
                        )
                    _children(pin=pin, pins=pins, handles=handles)
                except (OSError, ValueError, RuntimeError, OverflowError) as error:
                    errors.append({"pid": pin.pid, "error": _error(error)})
            for pin in pins[1:]:
                try:
                    _validate(pin)
                except (OSError, ValueError, RuntimeError, OverflowError) as error:
                    errors.append({"pid": pin.pid, "error": _error(error)})
            _validate(root)
            result["tree_status"] = "complete" if not errors else "partial"
            cache_path = userdata / _CACHE_RELATIVE
            cache = {
                name: _metadata(cache_path / name)
                for name in ("vc_redist.x86.exe", "vc_redist.x64.exe")
            }
            result["cache"] = {"fixed_default_only": True, "files": cache}
            if any(value["status"] != "observed" for value in cache.values()):
                errors.append({"operand": "cache", "status": "unknown"})
            _validate(root)
            log = _retain_default_log(
                directory=directory, path=userdata / _XENIA_LOG_RELATIVE
            )
            leaf: dict[str, object] = (
                _retain_setup_leaf(
                    pins=pins,
                    rows=rows,
                    cache=cache,
                    directory=directory,
                    handles=handles,
                )
                if result["tree_status"] == "complete"
                else {
                    "status": "unknown",
                    "raw_argv_retained": False,
                    "raw_executable_retained": False,
                    "private_bytes_in_summary": False,
                }
            )
            _finish_snapshot(result, leaf, log, errors, root)
        except (OSError, ValueError, RuntimeError, OverflowError) as error:
            if isinstance(error, _ChangedTreeError):
                result["tree_status"] = "partial"
            errors.append({"error": _error(error)})
    result["finished"] = time.monotonic()
    return result
