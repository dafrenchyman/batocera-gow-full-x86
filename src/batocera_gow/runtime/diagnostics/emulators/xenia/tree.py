"""Bounded operand reads from one admitted original-launcher process tree."""

import contextlib
import os
import re
import stat
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat

MAX_OPERAND_BYTES = 4096
_MAX_ACTORS = 64
_MAX_TASKS = 64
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


def read_operand(path: Path) -> bytes:
    """Read at most one bounded proc operand without consuming pipes."""
    with path.open("rb") as stream:
        value = stream.read(MAX_OPERAND_BYTES + 1)
    if len(value) > MAX_OPERAND_BYTES:
        msg = "Bootstrap operand overflow"
        raise OverflowError(msg)
    return value


def operand_error(
    error: OSError | ValueError | RuntimeError | OverflowError,
) -> dict[str, object]:
    """Retain only the original exception class and optional errno."""
    return {"class": type(error).__name__, "errno": getattr(error, "errno", None)}


def _descriptor(path: Path) -> dict[str, object]:
    target = str(path.readlink())
    if len(target) > MAX_OPERAND_BYTES:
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


def stdio(root: Path) -> list[dict[str, object]]:
    """Observe descriptor metadata without reading any descriptor bytes."""
    rows: list[dict[str, object]] = []
    for number in range(3):
        row: dict[str, object] = {"fd": number, "status": "unknown"}
        rows.append(row)
        try:
            row.update(_descriptor(root / "fd" / str(number)))
        except (OSError, ValueError, RuntimeError, OverflowError) as error:
            row["error"] = operand_error(error)
    return rows


def process_uids(root: Path) -> list[str]:
    """Read the admitted actor's four kernel credential identities."""
    return next(
        (
            line.split()[1:]
            for line in read_operand(root / "status").decode("ascii").splitlines()
            if line.startswith("Uid:")
        ),
        [],
    )


def actor_operands(pin: OwnedProcess) -> dict[str, object]:
    """Bracket bounded public metadata for one pinned tree actor."""
    root = Path(f"/proc/{pin.pid}")
    before = (root / "exe").stat()
    credentials = process_uids(root)
    if credentials != [str(os.getuid())] * 4:
        msg = "Bootstrap actor owner changed"
        raise RuntimeError(msg)
    fields = read_operand(root / "stat").rsplit(b")", 1)[1].split()
    arguments = read_operand(root / "cmdline").split(b"\0")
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
    wait = read_operand(root / "wchan").decode("ascii").strip()
    stdio_rows = stdio(root)
    result: dict[str, object] = {
        "pid": pin.pid,
        "start": pin.start,
        "parent": pin.parent,
        "tokens": tokens,
        "state": fields[0].decode("ascii"),
        "wchan": wait if re.fullmatch(r"[A-Za-z0-9_]{1,64}", wait) else None,
        "stdio": stdio_rows,
        "executable": {"device": before.st_dev, "inode": before.st_ino},
        "status": "complete"
        if all(row["status"] == "observed" for row in stdio_rows)
        else "partial",
    }
    after = (root / "exe").stat()
    if (
        not pin.valid()
        or process_stat(pin.pid) != (pin.parent, pin.start)
        or process_uids(root) != credentials
        or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
    ):
        msg = "Bootstrap actor pin changed"
        raise RuntimeError(msg)
    return result


def validate_pin(pin: OwnedProcess) -> None:
    """Require the same live parent, start time and current-user credentials."""
    if (
        not pin.valid()
        or process_stat(pin.pid) != (pin.parent, pin.start)
        or process_uids(Path(f"/proc/{pin.pid}")) != [str(os.getuid())] * 4
    ):
        msg = "Bootstrap tree changed after observation"
        raise RuntimeError(msg)


def launcher_pin(
    *, identity: tuple[int, int], owner_pid: int, handles: contextlib.ExitStack
) -> OwnedProcess:
    """Admit and register the original direct launcher pin with its owner."""
    root = OwnedProcess(identity[0])
    handles.callback(root.close)
    if root.start != identity[1] or root.parent != owner_pid:
        msg = "Original bootstrap launcher pin differs"
        raise RuntimeError(msg)
    validate_pin(root)
    return root


def children(
    *, pin: OwnedProcess, pins: list[OwnedProcess], handles: contextlib.ExitStack
) -> None:
    """Register only bounded direct descendants of the still-live admitted pin."""
    task_root = Path(f"/proc/{pin.pid}/task")
    with os.scandir(task_root) as tasks:
        for index, task in enumerate(tasks):
            if index >= _MAX_TASKS:
                msg = "Bootstrap task overflow"
                raise OverflowError(msg)
            for text in read_operand(Path(task.path) / "children").split():
                pid = int(text)
                if any(value.pid == pid for value in pins):
                    continue
                if len(pins) >= _MAX_ACTORS:
                    msg = "Bootstrap actor overflow"
                    raise OverflowError(msg)
                child = OwnedProcess(pid, pin)
                handles.callback(child.close)
                pins.append(child)
    validate_pin(pin)
