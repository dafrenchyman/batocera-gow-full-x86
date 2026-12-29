"""Fixed procfs sampler for incomplete device-free command pipes."""

import json
import os
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess

PIPE_SCAN_BYTES = 4096  # One bounded reply on a private pipe; no child log bytes.
PIPE_SCAN_ROWS = 32
_SCAN_ENTRIES = 4096
_SCAN_SECONDS = 0.1
_FDINFO_BYTES = 256


def _issue(error: Exception, operation: str, **identity: int) -> dict[str, object]:
    """Retain only fixed diagnostic codes and numeric kernel metadata."""
    status = "unavailable"
    if isinstance(error, (FileNotFoundError, ProcessLookupError)):
        status = "vanished"
    elif isinstance(error, OverflowError):
        status = "truncated"
    return {
        "status": status,
        "operation": operation,
        "errno": error.errno if isinstance(error, OSError) else None,
        **identity,
    }


def _matching_writer(
    path: Path, targets: Mapping[str, tuple[str, int]]
) -> tuple[str, str] | None:
    """Match the exact pipe and access mode, rejecting descriptor reuse."""
    target = path.readlink()
    match = targets.get(str(target))
    if match is None:
        return None
    channel, inode = match
    with (path.parent.parent / "fdinfo" / path.name).open("rb", buffering=0) as info:
        data = info.read(_FDINFO_BYTES + 1)
    if len(data) > _FDINFO_BYTES:
        raise OverflowError
    fields = {
        key: value.strip()
        for line in data.splitlines()
        for key, _, value in (line.partition(b":"),)
        if key in (b"ino", b"flags")
    }
    if b"ino" not in fields or b"flags" not in fields:
        message = "Pipe descriptor inode or flags unavailable"
        raise ValueError(message)
    if int(fields[b"ino"]) != inode or path.readlink() != target:
        raise ProcessLookupError
    mode = int(fields[b"flags"], 8) & os.O_ACCMODE
    access = {os.O_WRONLY: "write-only", os.O_RDWR: "read-write"}.get(mode)
    return (channel, access) if access is not None else None


def _read_comm(process: Path) -> str | None:
    """Read the kernel's bounded comm field, never argv or environment."""
    try:
        with (process / "comm").open("rb") as stream:
            name = stream.read(16).rstrip(b"\n")
    except OSError:
        return None
    return name.decode("ascii", "replace")


def _writer_row(
    process: Path,
    fd: int,
    writer: tuple[str, str],
    identity: dict[str, int],
    *,
    include_comm: bool,
) -> dict[str, object]:
    channel, access = writer
    row: dict[str, object] = {
        "status": "writer",
        "channel": channel,
        "fd": fd,
        "access": access,
        **identity,
    }
    if include_comm:
        row["comm"] = _read_comm(process)
    return row


def _sample_process(
    *,
    process: Path,
    targets: Mapping[str, tuple[str, int]],
    rows: list[dict[str, object]],
    take_entry: Callable[[], bool],
    include_comm: bool,
) -> None:
    """Attribute descriptor observations only to a still-pinned process."""
    pid = int(process.name)
    first_row = len(rows)
    identity = {"pid": pid}
    try:
        actor = OwnedProcess(pid)
        identity["start"] = actor.start
        try:
            with os.scandir(process / "fd") as descriptors:
                for descriptor in descriptors:
                    if not take_entry():
                        break
                    fd = int(descriptor.name)
                    try:
                        writer = _matching_writer(Path(descriptor.path), targets)
                    except (OSError, ValueError, OverflowError) as error:
                        rows.append(
                            _issue(error, "inspect-descriptor", fd=fd, **identity)
                        )
                        if isinstance(error, PermissionError):
                            break
                    else:
                        if writer is not None:
                            rows.append(
                                _writer_row(
                                    process,
                                    fd,
                                    writer,
                                    identity,
                                    include_comm=include_comm,
                                )
                            )
            if not actor.valid():
                raise ProcessLookupError
        finally:
            actor.close()
    except (FileNotFoundError, ProcessLookupError):
        # A departed process owns no live writer. It still costs a scan entry,
        # but must not spend the evidence budget for surviving processes.
        del rows[first_row:]
    except (OSError, ValueError, IndexError) as error:
        del rows[first_row:]
        rows.append(_issue(error, "inspect-process", **identity))


def _sample_result(
    rows: list[dict[str, object]], limit: str | None, error: OSError | None = None
) -> dict[str, object]:
    """Report the bounded observations, including a process-list failure."""
    status = "sampled"
    if error is not None:
        status = "unavailable"
        if len(rows) < PIPE_SCAN_ROWS:
            rows.append({**_issue(error, "list-processes"), "status": status})
        else:
            limit = "rows"
    elif limit or any(row["status"] != "writer" for row in rows):
        status = "partial"
    return {
        "status": status,
        "scanner_uid": os.geteuid(),
        "scanner_gid": os.getegid(),
        "rows": rows,
        "truncated": limit is not None
        or any(row["status"] == "truncated" for row in rows),
        "limited_by": limit,
    }


def sample_pipe_writers(
    *,
    proc: Path,
    deadline: float,
    pipes: dict[str, int],
    include_comm: bool = False,
) -> dict[str, object]:
    """Read exact pipe writer metadata under a bounded monotonic deadline."""
    deadline = min(time.monotonic() + _SCAN_SECONDS, deadline)
    remaining = _SCAN_ENTRIES
    limit: str | None = None
    rows: list[dict[str, object]] = []

    def take_entry() -> bool:
        nonlocal remaining, limit
        if time.monotonic() >= deadline:
            limit = "time"
        elif not remaining:
            limit = "entries"
        elif len(rows) >= PIPE_SCAN_ROWS:
            limit = "rows"
        else:
            remaining -= 1
        return limit is None

    targets = {f"pipe:[{inode}]": (channel, inode) for channel, inode in pipes.items()}
    try:
        with os.scandir(proc) as processes:
            for process in processes:
                if not take_entry():
                    break
                if not process.name.isdecimal() or int(process.name) == os.getpid():
                    continue
                _sample_process(
                    process=Path(process.path),
                    targets=targets,
                    rows=rows,
                    take_entry=take_entry,
                    include_comm=include_comm,
                )
                if limit is not None:
                    break
    except OSError as error:
        return _sample_result(rows, limit, error)
    return _sample_result(rows, limit)


def main() -> int:
    """Report only the two possible pipe inodes from the device-free owner."""
    proc, latest_deadline, stdout, stderr = sys.argv[1:]
    pipes = {
        channel: inode
        for channel, inode in (("stdout", int(stdout)), ("stderr", int(stderr)))
        if inode > 0
    }
    # Interpreter startup does not spend the scan budget, but still counts
    # toward the caller's wall limit.
    result = sample_pipe_writers(
        proc=Path(proc), deadline=float(latest_deadline), pipes=pipes
    )
    payload = json.dumps(result, separators=(",", ":")).encode("ascii")
    if len(payload) > PIPE_SCAN_BYTES:
        result.update(status="partial", rows=[], truncated=True, limited_by="output")
        payload = json.dumps(result, separators=(",", ":")).encode("ascii")
    sys.stdout.buffer.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
