"""Stock43 kernel ABI and independent app creator delivery observations."""

import errno
import json
import os
import stat
import struct
import time
from contextlib import closing
from pathlib import Path
from typing import override

from batocera_gow.runtime.input.process_pins import OwnedProcess
from tests.integration.local.runtime.input.transport.devices import Device
from tests.integration.local.runtime.input.transport.kernel import Kernel
from tests.integration.local.runtime.input.transport.protocol import EVENT, FilePath


class LegacyKernel(Kernel):
    """Model43 stock/kernel ABI while retaining actual app creator ancestry."""

    def __init__(self, root: Path, mode: str) -> None:
        """Keep real app source lifetimes and independent delivery observations."""
        super().__init__(root, mode.removeprefix("legacy-"))
        self.pad = Device(94, root / "event94", root / "kernel/input94")
        self.helper = Device(95, root / "event95", root / "kernel/input95")
        self.devices = (*self.devices, self.pad, self.helper)
        for device in (self.pad, self.helper):
            device.backing.write_bytes(b"modeled event node")
        self.real_write = os.write
        self.uinput = root / "uinput"
        self.uinput.write_bytes(b"modeled uinput")
        self.journal = self.directory / "input-events.json"
        self.journal.write_text("[]", encoding="utf-8")
        # The confined consumer reads root observations inside its private directory.
        self.journal.chmod(0o644)
        self.journal_events: list[dict[str, object]] = []
        self.final_release_observed = False

    def record_delivery(self, value: int) -> None:
        """Retain an edge only after the independent kernel/worker boundary acts."""
        marker = self.directory / "foreground-unfocus-while"
        role = "foreground"
        if marker.exists():
            identity = json.loads(marker.read_text(encoding="ascii"))
            try:
                with closing(OwnedProcess(identity["pid"])) as pin:
                    if pin.valid() and pin.start == identity["start"]:
                        role = "cover"
            except (FileNotFoundError, ProcessLookupError):
                pass
        self.journal_events.append(
            {
                "role": role,
                "action": "press" if value else "release",
                "monotonic_ns": time.monotonic_ns(),
            }
        )
        staged = self.journal.with_suffix(".tmp")
        staged.write_text(json.dumps(self.journal_events), encoding="utf-8")
        staged.chmod(0o644)
        staged.replace(self.journal)

    @override
    def emit(self, device: Device, code: int, value: int) -> None:
        super().emit(device, code, value)
        if device is self.final:
            self.record_delivery(value)

    @override
    def _map(self, path: FilePath) -> FilePath:
        if os.fsdecode(path) == "/dev/uinput":
            return self.uinput
        return super()._map(path)

    @override
    def _info(self, info: os.stat_result) -> os.stat_result:
        if self.physical_identity(info) == self.physical_identity(
            self.real_stat(self.uinput)
        ):
            values = list(info)
            values[0] = stat.S_IFCHR | 0o660
            return os.stat_result(values, {"st_rdev": os.makedev(10, 223)})
        return super()._info(info)

    @override
    def bits(self, descriptor: int, request: int, size: int) -> list[int]:
        del size
        self.update()
        device = self.streams[self.physical_identity(self.real_fstat(descriptor))]
        if request in (0x80604521, 0x80804521):
            return (
                [304, 305, 307, 315, 316]
                if device is self.pad
                else [139]
                if device in (self.source, self.helper)
                else [57, 139]
            )
        if request in (0x80084522, 0x80804522):
            return []
        return list(device.held)

    def write(self, descriptor: int, data: bytes) -> int:
        """Observe actual writes to the borrowed real app pad creator."""
        size = self.real_write(descriptor, data)
        if self.physical_identity(self.real_fstat(descriptor)) == self.pad.creator:
            for _seconds, _micros, kind, code, value in EVENT.iter_unpack(data):
                if kind:
                    self.edge(kind, code, value)
        return size

    def ioctl(
        self, descriptor: int, request: int, data: object, _mutate: int = 1
    ) -> int:
        """Return fixed Linux identity only for a real independently owned reader."""
        device = self.streams.get(self.physical_identity(self.real_fstat(descriptor)))
        if device is None or not isinstance(data, bytearray) or request != 0x80084502:
            raise OSError(errno.ENOTTY, "Not a modeled evdev identity request")
        data[:] = struct.pack("4H", 3, 0x1209, 0x4301, 1)
        return 0
