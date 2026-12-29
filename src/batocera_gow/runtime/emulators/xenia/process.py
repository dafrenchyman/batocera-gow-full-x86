"""Bounded owned-prefix and selected-PE identity shared by native lifecycle code."""

import os
from pathlib import Path

from batocera_gow.runtime.emulators.xenia.install import selected_canary_command
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

PREFIX = Path("/userdata/system/wine-bottles/xbox360")
CANARY = PREFIX / "xenia-canary/xenia_canary.exe"
MAX_BYTES = 1024 * 1024


def prefix_processes(prefix: Path = PREFIX) -> list[int]:
    """Find only same-account processes with this exact prefix in bounded procfs."""
    found = []
    expected = b"WINEPREFIX=" + os.fsencode(prefix)
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():
            continue
        try:
            if path.stat().st_uid != os.getuid():
                continue
            with (path / "environ").open("rb") as stream:
                payload = stream.read(MAX_BYTES + 1)
            if len(payload) > MAX_BYTES:
                message = "Wine prefix process environment exceeds bound"
                raise ValueError(message)
            if expected in payload.split(b"\0"):
                found.append(int(path.name))
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return sorted(found)


def process_environment(pid: int) -> dict[str, str]:
    """Borrow the actual generated environment privately; never publish its bytes."""
    with Path(f"/proc/{pid}/environ").open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES or not payload.endswith(b"\0"):
        message = "Missing or oversized generated Xenia environment"
        raise ValueError(message)
    return dict(
        os.fsdecode(item).split("=", 1)
        for item in payload[:-1].split(b"\0")
        if b"=" in item
    )


def selected_process(
    pid: int, rom: str, *, selection: ImageSelection, uid: int | None = None
) -> bool:
    """Join the selected stock PE actor, exact argv, account and owned prefix."""
    path = Path("/proc") / str(pid)
    if path.stat().st_uid != (os.getuid() if uid is None else uid) or not (
        path / "exe"
    ).samefile(StockContract(selection).wine_preloader):
        return False
    environment = process_environment(pid)
    with (path / "cmdline").open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        message = "Owned Wine process command exceeds bound"
        raise ValueError(message)
    command = os.fsdecode(payload).rstrip("\0").split("\0")
    return environment.get("WINEPREFIX") == str(PREFIX) and selected_canary_command(
        command, rom, selection=selection
    )
