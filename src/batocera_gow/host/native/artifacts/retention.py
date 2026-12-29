"""Original publication inventory and foreground ownership lock lifetime."""

import fcntl
import json
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.allocation import check_artifact_path
from batocera_gow.host.native.artifacts.registration import RETENTION_MEMBERS_SCHEMA

if TYPE_CHECKING:
    from batocera_gow.host.native.artifacts.contracts import ArtifactState


@dataclass
class ArtifactRetention:
    """Original publication inventory and one foreground lock lifetime."""

    registered: bool = False
    members: dict[str, object] = field(default_factory=dict)
    registration: dict[str, object] | None = None
    foreground_descriptor: int = -1

    def inventory_bytes(self, pin: os.stat_result) -> bytes:
        """Encode the original publication inventory for the pinned owner."""
        return (
            json.dumps(
                {
                    "schema": RETENTION_MEMBERS_SCHEMA,
                    "owner_pin": [pin.st_dev, pin.st_ino],
                    "owner_token": record(self.registration).get("owner_token"),
                    "members": self.members,
                },
                sort_keys=True,
            ).encode()
            + b"\n"
        )

    def run_token(self) -> object:
        """Return the registered shared run token, or no token before admission."""
        if self.registration is None:
            return None
        return record(self.registration.get("run_owner")).get("owner_token")

    def claim(self, publisher: "ArtifactState") -> None:
        """Acquire one foreground lock without replacing an original owner."""
        check_artifact_path(publisher)
        if self.foreground_descriptor >= 0:
            message = "Foreground evidence already has an active owner"
            raise NativeError(message)
        descriptor = self._open_foreground(publisher)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            os.close(descriptor)
            raise
        self.foreground_descriptor = descriptor

    def _open_foreground(self, publisher: "ArtifactState") -> int:
        if self.registered:
            descriptor = os.open(
                ".foreground-owner",
                os.O_RDWR | os.O_NOFOLLOW,
                dir_fd=publisher.descriptor,
            )
            info = os.fstat(descriptor)
            if record(self.registration).get("foreground_pin") != [
                info.st_dev,
                info.st_ino,
            ]:
                os.close(descriptor)
                message = "Original foreground owner lock changed"
                raise NativeError(message)
            return descriptor
        return os.open(
            ".foreground-owner",
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=0o600,
            dir_fd=publisher.descriptor,
        )

    def release(self) -> None:
        """Close the foreground lock without deleting evidence or registration."""
        if self.foreground_descriptor >= 0:
            os.close(self.foreground_descriptor)
            self.foreground_descriptor = -1
