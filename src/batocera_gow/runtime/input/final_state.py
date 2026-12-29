"""Observe original final creator metadata and sole compositor descriptor."""

import os
from collections.abc import Callable
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.processes import process_receipt
from batocera_gow.runtime.input.sources import (
    Source,
    final_input_descriptors,
    node_identity,
)

MAX_PACKET = 65536


class FinalKeyboard:
    """Observe original final metadata and compositor descriptors."""

    def __init__(
        self, *, final: Source, compositor: OwnedProcess, check: Callable[[], None]
    ) -> None:
        """Borrow the original route without acquiring or closing resources."""
        self.final = final
        self.compositor = compositor
        self.check = check

    def state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        """Independently inspect creator, live record bytes and sole LabWC FDs."""
        self.check()
        if (
            not self.final.valid()
            or self.final.node is None
            or self.final.udev is None
            or self.final.udev.record is None
            or not self.compositor.valid()
        ):
            msg = "Stock lifecycle lost the same final keyboard"
            raise RuntimeError(msg)
        record = self.final.udev.record
        if record.fd is None or record.identity is None:
            msg = "Final keyboard metadata disappeared"
            raise RuntimeError(msg)
        descriptor = os.open(
            record.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=record.fd
        )
        try:
            info = os.fstat(descriptor)
            content = os.read(descriptor, MAX_PACKET)
            if (
                (info.st_dev, info.st_ino) != record.identity
                or info.st_uid != 0
                or info.st_mode & 0o022
                or content != record.content
            ):
                msg = "Final keyboard metadata changed"
                raise RuntimeError(msg)
        finally:
            os.close(descriptor)
        node = self.final.node.path.stat()
        descriptors = final_input_descriptors(self.compositor.pid, node)
        if len(descriptors) != 1:
            msg = "Stock lifecycle requires the sole final LabWC FD"
            raise RuntimeError(msg)
        device: dict[str, object] = {
            "source": self.final.summary(),
            "creator": process_receipt(self.final.process),
            "creator_fd": self.final.number,
            "node_identity": list(node_identity(node)),
            "devt": node.st_rdev,
            "metadata_identity": list(record.identity),
            "metadata": content.decode("ascii"),
        }
        admission: list[dict[str, object]] = [
            {
                "fd": number,
                "node_identity": list(
                    node_identity(
                        Path(f"/proc/{self.compositor.pid}/fd/{number}").stat()
                    )
                ),
            }
            for number in descriptors
        ]
        return device, admission
