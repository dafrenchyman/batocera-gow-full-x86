"""Retain independent root callback evidence beyond the owned app lifetime."""

import json
import os
from pathlib import Path


def open_receipt_control(path: Path) -> int:
    """Open the fixed native control directory without following replacements."""
    descriptor = os.open(
        path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    info = os.fstat(descriptor)
    if (info.st_uid, info.st_gid) != (0, 0) or info.st_mode & 0o022:
        os.close(descriptor)
        message = "Unsafe stock receipt control directory"
        raise PermissionError(message)
    return descriptor


def publish_stock_game_receipt(
    directory: Path,
    expected: tuple[int, int],
    value: dict[str, object],
    *,
    filename: str = "stock-game-stop.json",
) -> None:
    """Publish once beneath the original root directory, never replace another file."""
    if filename not in ("stock-game-stop.json", "stock-game-stop-cold.json"):
        message = "Unsupported stock receipt filename"
        raise ValueError(message)
    control = open_receipt_control(directory)
    temporary = ".stock-game-stop.tmp"
    created = False
    try:
        info = os.fstat(control)
        if (info.st_dev, info.st_ino) != expected:
            message = "Stock receipt control directory changed"
            raise PermissionError(message)
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=control,
        )
        created = True
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(value, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(
            temporary,
            filename,
            src_dir_fd=control,
            dst_dir_fd=control,
            follow_symlinks=False,
        )
        os.unlink(temporary, dir_fd=control)
        created = False
        os.fsync(control)
    finally:
        if created:
            os.unlink(temporary, dir_fd=control)
        os.close(control)
