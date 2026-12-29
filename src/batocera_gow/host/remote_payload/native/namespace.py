"""Original local namespace authority and non-use-gated lifetime."""

import json
import os
import re
import stat
from pathlib import Path

from batocera_gow.common.files import (
    PRIVATE_FILE_MODE,
    identity,
    open_directory,
    read_at,
    write_at,
)
from batocera_gow.common.records import NativeError, record, text
from batocera_gow.host.development.remote import bind_sources

MOUNTINFO_PREFIX_FIELDS = 6
_PRIVATE_DIRECTORY_MODE = 0o700
_RETENTION_PIN_FIELDS = 5


class LocalNamespace:
    """An exclusively created root namespace, never an inferred cleanup grant."""

    def __init__(self, request: dict[str, object]) -> None:
        """Admit the exact local plan and machine before any namespace operation."""
        self.request = request
        self.value = record(request.get("local_namespace"))
        if set(self.value) != {
            "root",
            "run_id",
            "owner_token",
            "image",
            "build_id",
            "target_identity",
            "pin",
        }:
            message = "Unknown local namespace context"
            raise NativeError(message)
        self.root = Path(text(self.value.get("root")))
        self.run_id = text(self.value.get("run_id"))
        self.token = text(self.value.get("owner_token"))
        if (
            os.geteuid() != 0
            or os.getegid() != 0
            or re.fullmatch(r"[a-f0-9]{32}", self.run_id) is None
            or str(self.root) != "/tmp/gow-native-" + self.run_id  # noqa: S108 - exact owned namespace validation; original pins remain required.
            or request.get("host_root") != str(self.root)
            or re.fullmatch(r"[a-f0-9]{64}", self.token) is None
            or self.value.get("image") != request.get("image")
            or self.value.get("build_id") != request.get("build_id")
            or re.fullmatch(r"sha256:[a-f0-9]{64}", text(request.get("image"))) is None
            or re.fullmatch(r"[a-f0-9]{32}", text(request.get("build_id"))) is None
        ):
            message = "Invalid local namespace authority"
            raise NativeError(message)
        etc = open_directory(Path("/etc"))
        try:
            machine = read_at(etc, "machine-id", 128).decode("ascii").strip()
        finally:
            os.close(etc)
        expected = {"machine_id": machine}
        if (
            re.fullmatch(r"[a-f0-9]{32}", machine) is None
            or request.get("target") != "local"
            or request.get("target_identity") != expected
            or self.value.get("target_identity") != expected
        ):
            message = "Local target machine identity differs"
            raise NativeError(message)

    def marker(self) -> bytes:
        """Serialize the original plan without its subsequently observed pin."""
        return json.dumps(
            {key: value for key, value in self.value.items() if key != "pin"},
            sort_keys=True,
        ).encode()

    @staticmethod
    def pin(info: os.stat_result) -> dict[str, object]:
        """Retain the original filesystem and exact root permission identity."""
        return {
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
        }

    def saved_pin(self) -> dict[str, object]:
        """Validate the saved original namespace pin without reopening its path."""
        saved = record(self.value.get("pin"))
        marker = saved.get("marker")
        device, inode = saved.get("device"), saved.get("inode")
        if (
            set(saved) != {"device", "inode", "uid", "gid", "mode", "marker"}
            or any(
                type(saved.get(key)) is not int
                for key in ("device", "inode", "uid", "gid", "mode")
            )
            or saved["uid"] != 0
            or saved["gid"] != 0
            or saved["mode"] != _PRIVATE_DIRECTORY_MODE
            or type(device) is not int
            or type(inode) is not int
            or device < 0
            or inode <= 0
            or not isinstance(marker, list)
            or len(marker) != _RETENTION_PIN_FIELDS
            or any(type(value) is not int for value in marker)
            or marker[2:] != [stat.S_IFREG, 0, 0]
        ):
            message = "Invalid original local namespace pin"
            raise NativeError(message)
        return saved

    def _check_original(self, descriptor: int, saved: dict[str, object]) -> None:
        """Join the live root descriptor and marker to the original saved pin."""
        observed = self.pin(os.fstat(descriptor))
        if (
            observed != {key: saved.get(key) for key in observed}
            or observed["uid"] != 0
            or observed["gid"] != 0
            or observed["mode"] != _PRIVATE_DIRECTORY_MODE
        ):
            message = "Original local namespace pin changed"
            raise NativeError(message)
        marker = os.stat(
            ".native-local-owner", dir_fd=descriptor, follow_symlinks=False
        )
        if (
            identity(marker) != saved.get("marker")
            or stat.S_IMODE(marker.st_mode) != PRIVATE_FILE_MODE
            or read_at(descriptor, ".native-local-owner", 16384, owner=(0, 0))
            != self.marker()
        ):
            message = "Original local namespace owner changed"
            raise NativeError(message)

    def checked(self) -> int:
        """Check the saved original root and private owner through a live fd."""
        saved = self.saved_pin()
        descriptor = open_directory(self.root)
        try:
            self._check_original(descriptor, saved)
        except BaseException:
            os.close(descriptor)
            raise
        return descriptor

    def create(self) -> dict[str, object]:
        """Allocate only the exact unallocated plan and return durable root pins."""
        if self.value.get("pin") is not None:
            message = "Local namespace creation requires an unallocated plan"
            raise NativeError(message)
        parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        try:
            info = os.fstat(parent)
            if info.st_uid != 0 or not info.st_mode & stat.S_ISVTX:
                message = "Unsafe local namespace parent"
                raise NativeError(message)
            os.mkdir(self.root.name, 0o700, dir_fd=parent)
            descriptor = open_directory(self.root)
            try:
                os.fchmod(descriptor, 0o700)
                write_at(descriptor, ".native-local-owner", self.marker())
                pin = {
                    **self.pin(os.fstat(descriptor)),
                    "marker": identity(
                        os.stat(
                            ".native-local-owner",
                            dir_fd=descriptor,
                            follow_symlinks=False,
                        )
                    ),
                }
                os.fsync(descriptor)
                os.fsync(parent)
            finally:
                os.close(descriptor)
        finally:
            os.close(parent)
        return {
            "local_namespace": {**self.value, "pin": pin},
            "effective_identity": {"uid": os.geteuid(), "gid": os.getegid()},
        }

    def _require_unused(self, containers: list[dict[str, object]]) -> None:
        """Require a fresh complete bind and mount observation of this exact root."""
        self.saved_pin()
        for source in bind_sources(containers):
            if source.is_relative_to(self.root) or self.root.is_relative_to(source):
                message = "Local namespace still has a Docker bind consumer"
                raise NativeError(message)
        for line in (
            Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        ):
            fields = line.split()
            if len(fields) < MOUNTINFO_PREFIX_FIELDS:
                message = "Local namespace mount visibility is incomplete"
                raise NativeError(message)
            mount = Path(
                re.sub(
                    r"\\([0-7]{3})",
                    lambda match: chr(int(match.group(1), 8)),
                    fields[4],
                )
            )
            if mount.is_relative_to(self.root):
                message = "Local namespace has an active mount"
                raise NativeError(message)

    def inspect(self, containers: list[dict[str, object]]) -> dict[str, object]:
        """Observe original namespace presence without allocating or removing it."""
        self.saved_pin()
        parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        try:
            try:
                os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError as error:
                self._require_unused(containers)
                try:
                    os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    return {
                        "present": False,
                        "non_use_verified": True,
                        "local_namespace": self.value,
                    }
                message = "Local namespace appeared during inspection"
                raise NativeError(message) from error
        finally:
            os.close(parent)
        descriptor = self.checked()
        os.close(descriptor)
        return {
            "present": True,
            "non_use_verified": False,
            "local_namespace": self.value,
        }

    def remove(self, containers: list[dict[str, object]]) -> dict[str, object]:
        """Require original authority and fresh bind/mount non-use before removal."""
        self._require_unused(containers)
        parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
        try:
            try:
                os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                return {
                    "removed": True,
                    "already_absent": True,
                    "non_use_verified": True,
                    "local_namespace": self.value,
                }
        finally:
            os.close(parent)
        descriptor = self.checked()
        try:
            names = set(os.listdir(descriptor))  # noqa: PTH208 - list through the checked original directory fd.
            if names - {".native-local-owner", "test-runs"}:
                message = "Unknown local namespace content prevents removal"
                raise NativeError(message)
            if "test-runs" in names:
                os.rmdir("test-runs", dir_fd=descriptor)
            os.unlink(".native-local-owner", dir_fd=descriptor)
            os.fsync(descriptor)
            parent = open_directory(Path("/tmp"))  # noqa: S108 - fixed namespace parent; private roots require original ownership pins.
            try:
                if self.pin(
                    os.stat(self.root.name, dir_fd=parent, follow_symlinks=False)
                ) != self.pin(os.fstat(descriptor)):
                    message = "Local namespace replaced before removal"
                    raise NativeError(message)
                os.rmdir(self.root.name, dir_fd=parent)
                os.fsync(parent)
            finally:
                os.close(parent)
        finally:
            os.close(descriptor)
        return {
            "removed": True,
            "non_use_verified": True,
            "local_namespace": self.value,
        }
