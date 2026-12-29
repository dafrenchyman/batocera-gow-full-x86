"""Keep modeled Source acquisition and its production cleanup together."""

import os
from pathlib import Path
from typing import TYPE_CHECKING, override

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import Source
from tests.integration.local.runtime.input.transport.devices import Device

if TYPE_CHECKING:
    from tests.integration.local.runtime.input.transport.kernel import Kernel
    from tests.integration.local.runtime.input.transport.legacy_kernel import (
        LegacyKernel,
    )


class Final(Source):
    """Replace initial kernel construction only; use production Source cleanup."""

    def __init__(
        self, kernel: "Kernel", process: OwnedProcess, creator: int, number: int
    ) -> None:
        """Initialize production Source ownership before modeled acquisition."""
        self.kernel = kernel
        super().__init__(
            process=process,
            creator=(number, creator),
            name="input92",
            gid=1000,
            publish_shortcuts=False,
        )

    @override
    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Model kernel construction under Source's real initialization cleanup."""
        del suite, publish_shortcuts
        self.name, self.final, self.devt = "batocera hotkeys", True, os.makedev(13, 92)
        self.node = self.kernel.node_type()(Path("/dev/input/event92"), self.devt, gid)
        self.reader = self.node.open()
        self.udev = self.kernel.publisher_type()(
            syspath=self.kernel.final.sysfs,
            node=self.node.path,
            devt=self.devt,
            valid=self.valid,
            required_class="ID_INPUT_KEY",
        )

    @override
    def valid(self) -> bool:
        """Pin the actual creator process and kernel lifetime independently."""
        self.kernel.update()
        return (
            self.creator is not None
            and self.process.valid()
            and not self.kernel.final.removed
        )


class LegacySource(Source):
    """Supply modeled construction only, preserving production Source.close."""

    def __init__(
        self,
        *,
        kernel: "LegacyKernel",
        device: Device,
        process: OwnedProcess,
        creator: tuple[int, int],
        name: str,
    ) -> None:
        """Initialize production ownership around the actual app creator."""
        self.kernel, self.device, self.input_name = kernel, device, name
        super().__init__(
            process=process,
            creator=creator,
            name=device.name,
            gid=1000,
            publish_shortcuts=True,
        )

    @override
    def acquire(self, gid: int, *, suite: bool, publish_shortcuts: bool) -> None:
        """Supply only external node acquisition under Source's real cleanup."""
        del suite, publish_shortcuts
        self.name, self.final, self.devt = self.input_name, False, self.device.devt
        self.node = self.kernel.node_type()(self.device.event, self.devt, gid)
        self.reader = self.node.open()

    @override
    def valid(self) -> bool:
        """Keep creator identity, pinned app lifetime and kernel removal independent."""
        self.kernel.update()
        return (
            self.creator is not None
            and self.process.valid()
            and not self.device.removed
            and self.kernel.physical_identity(self.kernel.real_fstat(self.creator))
            == self.device.creator
        )
