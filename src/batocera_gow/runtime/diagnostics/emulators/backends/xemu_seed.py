"""Bounded xemu seed observations for owned emulator diagnostics."""

import contextlib
import os
import stat
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    STOCK_XBOX_HDD_BYTES,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.media.catalog import XEMU_HDD_USE


def seed_xemu_hdd(userdata: Path, seed: Path) -> dict[str, object]:
    """Copy the protected stock seed into fresh owned Xbox state.

    Writable directories must belong to the app on the userdata filesystem.
    Existing HDD/EEPROM/config files are refused, never adopted from a home.
    """
    require(userdata.resolve() == userdata, "Disposable userdata is symlinked")
    root = os.open(userdata, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    directories: list[int] = []
    try:
        root_info = os.fstat(root)
        require(root_info.st_uid == os.getuid(), "Disposable userdata owner differs")
        for relative in ("saves/xbox", "system/configs/xemu", "system/cache"):
            parent = os.dup(root)
            try:
                for part in relative.split("/"):
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(part, mode=0o700, dir_fd=parent)
                    child = os.open(
                        part,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=parent,
                    )
                    os.close(parent)
                    parent = child
                    info = os.fstat(child)
                    require(
                        info.st_uid == os.getuid() and info.st_dev == root_info.st_dev,
                        "Xbox writable directory escaped owned userdata",
                    )
                directories.append(parent)
            finally:
                if parent not in directories:
                    os.close(parent)
        saves, configs, _ = directories
        for directory, name in (
            (saves, "xbox_hdd.qcow2"),
            (saves, "xemu_eeprom.bin"),
            (configs, "xemu.toml"),
        ):
            try:
                os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                continue
            message = "Xbox disposable state is not fresh"
            raise ProbeError(message)
        descriptor = os.open(seed, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(descriptor, "rb") as source:
            info = os.fstat(source.fileno())
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_size == STOCK_XBOX_HDD_BYTES
                and info.st_uid == 0
                and not info.st_mode & 0o022
                and not os.access(seed, os.W_OK),
                "Stock Xbox HDD source is not protected",
            )
            destination = os.open(
                "xbox_hdd.qcow2",
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                0o600,
                dir_fd=saves,
            )
            with os.fdopen(destination, "w+b") as target:
                while chunk := source.read(65536):
                    target.write(chunk)
                target.flush()
                source.seek(0)
                target.seek(0)
                while chunk := source.read(65536):
                    require(
                        target.read(len(chunk)) == chunk,
                        "Stock Xbox HDD changed while copying",
                    )
                after = os.fstat(source.fileno())
                require(
                    not target.read(1)
                    and (info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                    == (after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                    "Stock Xbox HDD changed while copying",
                )
                target_info = os.fstat(target.fileno())
            require(
                os.stat("xbox_hdd.qcow2", dir_fd=saves, follow_symlinks=False).st_ino
                == target_info.st_ino
                and target_info.st_uid == os.getuid(),
                "Disposable Xbox HDD identity changed",
            )
        require(
            userdata.stat().st_ino == root_info.st_ino,
            "Disposable userdata identity changed",
        )
        return {
            "status": "available",
            "route": "stock",
            "source_identity": str(seed),
            "source_readonly": True,
            "use_disposition": XEMU_HDD_USE,
            "owned_copy": True,
        }
    finally:
        for directory in directories:
            os.close(directory)
        os.close(root)
