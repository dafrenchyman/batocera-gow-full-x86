"""Admit only Wolf2438's control sentinel in its proven per-application bind."""

import fcntl
import os
import re
import stat
from contextlib import ExitStack
from pathlib import Path

MOUNTINFO_TARGET_FIELDS = 6
MOUNTINFO_SOURCE_FIELDS = 2
WOLF_CONTROL_MODE = 0o777


class WolfUdevHome:
    """Hold the app-home lease while replacing its exact fake-udev sentinel.

    Wolf2438 creates an empty regular root-owned mode0777 control marker, not
    a listening service. The real private daemon needs that pathname. A real
    endpoint or an unproven bind is never adopted, removed or repaired.
    """

    def __init__(self, *, home: Path, directory: Path) -> None:
        """Configure literal mount targets without opening or changing them."""
        self.home: Path = home
        self.directory: Path = directory
        self._resources: ExitStack = ExitStack()
        self.receipt: dict[str, object] | None = None

    def close(self) -> None:
        """Release descriptors and the home lease after the private service exits."""
        self._resources.close()

    @staticmethod
    def _identity(info: os.stat_result) -> tuple[int, int]:
        return info.st_dev, info.st_ino

    @staticmethod
    def _sentinel_identity(info: os.stat_result) -> tuple[int, ...]:
        return (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )

    def _open_directory(self, path: Path | str, *, parent: int | None = None) -> int:
        descriptor = os.open(
            path,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=parent,
        )
        self._resources.callback(os.close, descriptor)
        return descriptor

    @staticmethod
    def _mount(descriptor: int, target: Path) -> tuple[str, str, str]:
        """Bind the actual open descriptor's mount ID to one literal mount target."""
        fields = dict(
            line.split(":", 1)
            for line in Path(f"/proc/self/fdinfo/{descriptor}").read_text().splitlines()
            if ":" in line
        )
        mount_id = fields.get("mnt_id", "").strip()
        with Path("/proc/self/mountinfo").open(encoding="utf-8") as stream:
            raw = stream.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            message = "Wolf udev mount observations exceed the bound"
            raise RuntimeError(message)
        matches = []
        for line in raw.splitlines():
            before, separator, after = line.partition(" - ")
            values, filesystem = before.split(), after.split()
            if (
                not separator
                or len(values) < MOUNTINFO_TARGET_FIELDS
                or len(filesystem) < MOUNTINFO_SOURCE_FIELDS
            ):
                message = "Invalid Wolf udev mount observation"
                raise RuntimeError(message)
            if values[0] != mount_id:
                continue
            unescaped = [
                re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)
                for value in (values[3], values[4], filesystem[1])
            ]
            if unescaped[1] != str(target) or "rw" not in values[5].split(","):
                message = "Wolf udev target is not its own writable bind mount"
                raise RuntimeError(message)
            matches.append((values[2], unescaped[0], unescaped[2]))
        if len(matches) != 1:
            message = "Wolf udev bind mount identity is unproven"
            raise RuntimeError(message)
        return matches[0]

    def acquire(self) -> dict[str, object]:
        """Remove one exact sentinel after pinned mount, parent and lease checks.

        The caller must retain this owner until its daemon and all consumers have
        exited. All failures release the lease and preserve the existing endpoint.
        """
        if self.receipt is not None:
            message = "Wolf udev home lease is already acquired"
            raise RuntimeError(message)
        try:
            return self._acquire()
        except BaseException:
            self.close()
            raise

    def _acquire(self) -> dict[str, object]:
        home = self._open_directory(self.home)
        try:
            fcntl.flock(home, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            message = "Wolf application home is already leased"
            raise RuntimeError(message) from error
        expected = self._open_directory("udev", parent=home)
        directory = self._open_directory(self.directory)
        parent_info = os.fstat(directory)
        if (
            parent_info.st_uid != 0
            or parent_info.st_mode & 0o022
            or self._identity(parent_info) != self._identity(os.fstat(expected))
        ):
            message = "Wolf udev directory differs from the owned application home"
            raise RuntimeError(message)
        home_mount = self._mount(home, self.home)
        udev_mount = self._mount(directory, self.directory)
        if (
            home_mount[0] != udev_mount[0]
            or home_mount[2] != udev_mount[2]
            or str(Path(home_mount[1]) / "udev") != udev_mount[1]
        ):
            message = "Wolf udev bind source differs from the application state"
            raise RuntimeError(message)
        data = self._open_directory("data", parent=directory)
        data_info = os.fstat(data)
        if data_info.st_uid != 0 or data_info.st_mode & 0o022:
            message = "Private udev data is not root-controlled"
            raise RuntimeError(message)
        control = os.open(
            "control",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
        self._resources.callback(os.close, control)
        info = os.fstat(control)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or stat.S_IMODE(info.st_mode) != WOLF_CONTROL_MODE
            or info.st_nlink != 1
            or info.st_size != 0
            or os.read(control, 1)
        ):
            message = "Refusing an existing udev control endpoint"
            raise RuntimeError(message)
        # No application consumer exists yet. Pin both directory names and recheck
        # the complete marker identity immediately before this one unlink.
        if (
            self._sentinel_identity(
                os.stat("control", dir_fd=directory, follow_symlinks=False)
            )
            != self._sentinel_identity(info)
            or self._sentinel_identity(os.fstat(control))
            != self._sentinel_identity(info)
            or os.fstat(directory) != parent_info
            or self._identity(os.stat("udev", dir_fd=home, follow_symlinks=False))
            != self._identity(parent_info)
            or self._identity(self.home.lstat()) != self._identity(os.fstat(home))
            or self._identity(self.directory.lstat()) != self._identity(parent_info)
            or self._mount(home, self.home) != home_mount
            or self._mount(directory, self.directory) != udev_mount
            or os.stat("data", dir_fd=directory, follow_symlinks=False) != data_info
        ):
            message = "Wolf udev sentinel or its owned bind changed before removal"
            raise RuntimeError(message)
        os.unlink("control", dir_fd=directory)
        self.receipt = {
            "scope": "Wolf2438 empty regular control sentinel only",
            "home_identity": list(self._identity(os.fstat(home))),
            "udev_identity": list(self._identity(parent_info)),
            "control_identity": list(self._identity(info)),
            "home_mount": list(home_mount),
            "udev_mount": list(udev_mount),
            "home_lease_held": True,
            "sentinel_removed": True,
        }
        return self.receipt
