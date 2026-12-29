"""Protected prefix operands and bounded private receipts for Winebus controls."""

import base64
import json
import os
import shutil
import stat
from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import object_record

from .contracts import (
    DRIVER,
    FILES,
    MAX_FILE_BYTES,
    MAX_RECEIPT_BYTES,
    PENDING,
    ROOT,
    UPDATE,
)


def prefix_identity(prefix: Path) -> list[int]:
    """Require app ownership and retain the prefix directory's inode and labels."""
    info = prefix.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        message = "Wine fixture prefix lost app ownership or directory identity"
        raise RuntimeError(message)
    return [
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        stat.S_IMODE(info.st_mode),
    ]


def snapshot(prefix: Path) -> dict[str, tuple[dict[str, object], bytes | None]]:
    """Read bounded protected operands with their original metadata and bytes."""
    result: dict[str, tuple[dict[str, object], bytes | None]] = {}
    for relative in FILES:
        path = prefix / relative
        try:
            info = path.lstat()
        except FileNotFoundError:
            result[relative] = ({"kind": "absent"}, None)
            continue
        metadata: dict[str, object] = {
            "kind": "file",
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
            "mtime_ns": info.st_mtime_ns,
            "size": info.st_size,
        }
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            message = "Unsafe or oversized selected Wine comparison operand"
            raise RuntimeError(message)
        with path.open("rb") as stream:
            payload = stream.read(MAX_FILE_BYTES + 1)
        if len(payload) > MAX_FILE_BYTES:
            message = "Wine comparison operand grew beyond its bound"
            raise RuntimeError(message)
        result[relative] = (metadata, payload)
    return result


def require_unchanged(
    prefix: Path, before: dict[str, tuple[dict[str, object], bytes | None]]
) -> dict[str, object]:
    """Reject any protected operand change and return the original comparison facts."""
    after = snapshot(prefix)
    if before != after:
        changed = {
            name: {
                "before": before[name][0],
                "after": after[name][0],
                "before_sample_base64": base64.b64encode(
                    (before[name][1] or b"")[:1024]
                ).decode("ascii"),
                "after_sample_base64": base64.b64encode(
                    (after[name][1] or b"")[:1024]
                ).decode("ascii"),
            }
            for name in before
            if before[name] != after[name]
        }
        error = RuntimeError("Wine guard changed protected structural/update operands")
        error.add_note(json.dumps(changed)[:8192])
        raise error
    return {
        "equal": True,
        "bytes_equal": True,
        "before": {key: row[0] for key, row in before.items()},
        "after": {key: row[0] for key, row in after.items()},
    }


def load_receipt(path: Path) -> dict[str, object]:
    """Admit one bounded private regular-file receipt without changing its contents."""
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_mode & 0o077
        or info.st_size > MAX_RECEIPT_BYTES
    ):
        message = "Unsafe or oversized private Wine receipt"
        raise RuntimeError(message)
    return object_record(json.loads(path.read_bytes()))


def baseline_copy(name: str) -> Path:
    """Allocate one control prefix from the already settled healthy baseline."""
    prefix = ROOT / name
    if name == "empty-prefix":
        prefix.mkdir(mode=0o700)
    elif name == "partial-prefix":
        prefix.mkdir(mode=0o700)
        shutil.copy2(ROOT / "baseline/system.reg", prefix / "system.reg")
    else:
        shutil.copytree(ROOT / "baseline", prefix, symlinks=True)
    return prefix


def damage(prefix: Path, name: str, epoch: int) -> None:
    """Apply only the named structural or update damage to this owned control prefix."""
    missing = {
        "missing-system-registry": "system.reg",
        "missing-user-registry": "user.reg",
        "missing-default-registry": "userdef.reg",
        "missing-driver": DRIVER,
        "missing-timestamp": ".update-timestamp",
    }
    if name in missing:
        (prefix / missing[name]).unlink()
    elif name == "pending-initialization":
        (prefix / PENDING).write_bytes(b"interrupted controlled initialization\n")
    elif name in UPDATE:
        marker = {
            "stale-timestamp": str(epoch + 1).encode() + b"\n",
            "malformed-timestamp": b"invalid\n",
            "oversized-timestamp": b"9" * 100,
        }[name]
        (prefix / ".update-timestamp").write_bytes(marker)
