"""Original game actor receipts and bounded process/clock observations."""

import json
import os
import time
from pathlib import Path

from .contract import PROVIDER_CONTRACT_VERSION, ProviderError, validate_actor_receipt

_MAX_PROC_BYTES = 1024 * 1024
_STAT_START = 19


def read_proc(path: Path, maximum: int = _MAX_PROC_BYTES) -> bytes:
    """Read a finite proc operand or retain its actual acquisition failure."""
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        message = "Provider observation exceeds its finite byte bound"
        raise ProviderError(message)
    return data


def file_identity(info: os.stat_result) -> list[int]:
    """Return the kernel device/inode pair without inferring a source."""
    return [info.st_dev, info.st_ino]


def clock_record() -> dict[str, object]:
    """Name the kernel monotonic clock and actual boot/time namespace."""
    return {
        "name": "CLOCK_MONOTONIC",
        "boot_id": read_proc(Path("/proc/sys/kernel/random/boot_id"), 128)
        .decode("ascii")
        .strip(),
        "time_namespace": file_identity(Path("/proc/self/ns/time").stat()),
    }


def process_record(pid: int) -> dict[str, object]:
    """Observe one live process identity and its actual namespaces."""
    root = Path(f"/proc/{pid}")
    raw = read_proc(root / "stat", 8192)
    fields = raw[raw.rindex(b")") + 2 :].split()
    if len(fields) <= _STAT_START or fields[0] in (b"Z", b"X", b"x"):
        message = "Original provider actor is not live"
        raise ProcessLookupError(message)
    return {
        "pid": pid,
        "parent": int(fields[1]),
        "start": int(fields[_STAT_START]),
        "pid_namespace": file_identity((root / "ns/pid").stat()),
        "mount_namespace": file_identity((root / "ns/mnt").stat()),
        "executable": file_identity((root / "exe").stat()),
    }


def process_argv(pid: int) -> list[str]:
    """Read the complete bounded original process argument vector."""
    raw = read_proc(Path(f"/proc/{pid}/cmdline"), 65536)
    if not raw.endswith(b"\0"):
        message = "Provider process arguments are incomplete"
        raise ProviderError(message)
    return [os.fsdecode(item) for item in raw[:-1].split(b"\0")]


def actor_receipt(  # noqa: PLR0913 - keep independently pinned actor, creator, media, renderer and release operands explicit.
    *,
    pid: int,
    launcher: int,
    media: str,
    media_identity: str,
    renderer: str,
    legacy: bool,
) -> dict[str, object]:
    """Capture the early game pin before metadata helpers or rendering work.

    The caller retains its original pidfd. Native44 additionally reads the
    existing stock-dispatched root gameStart receipt. Legacy43 uses actual
    configgen invocation and its direct stock ELF child, not a native receipt.
    """
    actor = process_record(pid)
    creator = process_record(launcher)
    game_start: object = None
    if not legacy:
        game_start = json.loads(
            read_proc(Path("/run/gow-full-x86-native/stock-game-stop.json"), 65536)
        )
    value: dict[str, object] = {
        "schema": PROVIDER_CONTRACT_VERSION,
        "actor": actor,
        "launcher": creator,
        "argv": process_argv(pid),
        "launcher_argv": process_argv(launcher),
        "media": media,
        "media_identity": media_identity,
        "renderer": renderer,
        "clock": clock_record(),
        "observed_ns": time.monotonic_ns(),
        "launch_route": "stock-configgen" if legacy else "stock-batocera-launch",
        "game_start": game_start,
    }
    if actor != process_record(pid) or creator != process_record(launcher):
        message = "Provider game ancestry changed during acquisition"
        raise ProviderError(message)
    return validate_actor_receipt(value)
