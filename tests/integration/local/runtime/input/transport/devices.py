"""Device observations and production Source acquisition at modeled boundaries."""

import os
import signal
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from batocera_gow.runtime.input.process_pins import OwnedProcess

if TYPE_CHECKING:
    import subprocess


@dataclass
class Device:
    """Keep independently observable backing inodes, creators and event readers."""

    number: int
    backing: Path
    sysfs: Path
    creator: tuple[int, int] | None = None
    node_info: os.stat_result | None = None
    process: "subprocess.Popen[bytes] | BorrowedChild | None" = None
    created: bool = False
    removed: bool = False
    held: list[int] = field(default_factory=list)
    writers: list[int] = field(default_factory=list)

    @property
    def name(self) -> str:
        """Return this model's fixed kernel name."""
        return "input" + str(self.number)

    @property
    def event(self) -> Path:
        """Use the production literal event-node namespace."""
        return Path("/dev/input/event" + str(self.number))

    @property
    def devt(self) -> int:
        """Encode the independent modeled Linux input device number."""
        return os.makedev(13, self.number)


class BorrowedChild:
    """Observe a real app-owned child without ever claiming its wait operation."""

    stdin: BinaryIO | None = None
    stdout: BinaryIO | None = None

    def __init__(self, pin: OwnedProcess) -> None:
        """Borrow a real process pin without taking ownership of its wait."""
        self.pin, self.pid = pin, pin.pid

    def poll(self) -> int | None:
        """Return liveness only; the app separately retains actual wait status."""
        return None if self.pin.valid() else -signal.SIGKILL
