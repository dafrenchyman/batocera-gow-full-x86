"""Behavioral stock model using ordinary files and sockets, never input devices."""

import json
import os
import socket
from pathlib import Path

import batocera_gow.runtime.input.worker.lifecycle as input_worker_lifecycle


class Device:
    """Retain a real file descriptor and modeled kernel key state."""

    def __init__(self, path: Path, log: list[str], role: str) -> None:
        """Open an ordinary file as a modeled retained device."""
        self.fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
        self.path = "/dev/input/event91" if role == "reader" else str(path)
        self.log = log
        self.role = role
        self.keys = [30, 57] if role == "reader" else []
        self.events: dict[int, list[int]] = {0: [0], 1: [57], 2: [0, 1, 8]}

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Return modeled numeric capabilities, not kernel evidence."""
        del verbose, absinfo
        return self.events

    def active_keys(self) -> list[int]:
        """Report modeled held keys for observable release ordering."""
        self.log.append("active-keys")
        return self.keys

    def close(self) -> None:
        """Close this ordinary descriptor once."""
        if self.fd >= 0:
            self.log.append(self.role + "-close")
            os.close(self.fd)
            self.fd = -1


class Target:
    """Retain a creator file and actual modeled target reader."""

    def __init__(self, *, directory: Path, devnode: str, log: list[str]) -> None:
        """Model the native opener's inheritable creator and separate reader."""
        self.fd = os.open(devnode, os.O_RDWR)
        os.set_inheritable(self.fd, True)  # noqa: FBT003 - model actual evdev's non-CLOEXEC opener.
        self.device: Device | None = Device(directory / "reader", log, "reader")
        self.directory = directory
        self.log = log

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Record output through stock evdev's positional-only borrowed API."""
        self.log.append(f"write:{etype}:{code}:{value}")
        if etype == 0 and code == 1:
            # Model only the event delivery boundary for the real root/child
            # protocol fixture's empty-mapping consumer.
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
                channel.sendto(
                    str(value).encode(), str(self.directory / "completion-events")
                )

    def syn(self) -> None:
        """Record the modeled frame boundary."""
        self.log.append("syn")

    def close(self) -> None:
        """Close the modeled reader and creator exactly once."""
        if self.device is not None:
            self.device.close()
        if self.fd >= 0:
            self.log.append("creator-close")
            os.close(self.fd)
            self.fd = -1


class Source:
    """Use the inspected Source.device/_device/getTargetKeys retained paths."""

    def __init__(self, path: Path, log: list[str]) -> None:
        """Retain the inspected stock source data shapes."""
        self._device = Device(path, log, "source")
        self.device: dict[str, object] = {
            "fd": self._device.fd,
            "path": str(path),
            "name": "modeled-source",
        }
        self.keys = {
            "key": {"KEY_SPACE": True},
            "rel": {"REL_X": True, "REL_Y": True, "REL_WHEEL": True},
        }

    def getTargetKeys(self) -> dict[str, dict[str, bool]]:  # noqa: N802 - actual stock API.
        """Return the currently admitted modeled mapping union."""
        return self.keys

    def fileno(self) -> int:
        """Return the actual modeled source descriptor."""
        return self._device.fd


class Controller:
    """Own a real app-local datagram control socket."""

    def __init__(self, directory: Path, log: list[str]) -> None:
        """Bind a real, disposable app-local controller socket."""
        self.path = directory / "evmapy.socket"
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        try:
            self._socket.bind(str(self.path))
        except OSError:
            self._socket.close()
            raise
        self.log = log

    def cleanup(self) -> None:
        """Close and remove this fixture's controller endpoint."""
        self.log.append("controller-close")
        self._socket.close()
        self.path.unlink()

    def fileno(self) -> int:
        """Return the owned datagram socket descriptor."""
        return self._socket.fileno()

    def detach(self) -> int:
        """Transfer the still-open descriptor after partial construction."""
        return self._socket.detach()


class Evdev:
    """Replace only the expensive stock dependency at the lifecycle seam."""

    def __init__(self, directory: Path, log: list[str]) -> None:
        """Select explicit modeled constructor behavior."""
        self.directory = directory
        self.log = log
        self.calls: list[tuple[dict[int, list[int]], str, str]] = []
        self.fail = False
        self.UInput = self.create
        self.ecodes = Codes()

    def create(
        self,
        *,
        events: dict[int, list[int]],
        name: str,
        devnode: str = "/dev/uinput",
        max_effects: int = 96,
    ) -> Target:
        """Record the exact stock arguments and open only ordinary files."""
        del max_effects  # Ordinary-file fixtures do not emulate kernel FF allocation.
        self.calls.append((events, name, devnode))
        if self.fail:
            raise NoTargetError
        self.log.append("create")
        return Target(directory=self.directory, devnode=devnode, log=self.log)


class Codes:
    """Independent numeric output expectations from inspected stock API."""

    def __init__(self) -> None:
        """Use independently specified Linux numeric event values."""
        self.ecodes = {
            "KEY_SPACE": 57,
            "KEY_MENU": 139,
            "REL_X": 0,
            "REL_Y": 1,
            "REL_WHEEL": 8,
        }


class NoTargetError(Exception):
    """Model actual stock's caught evdev UInputError."""


class Terminated(Exception):  # noqa: N818 - models stock's SIGTERMReceivedException.
    """Model stock's _run termination exception."""


class Mux:
    """Construct real retained resources and process one modeled stock turn."""

    def __init__(self, owner: "Stock") -> None:
        """Follow inspected stock resource acquisition order."""
        self.owner = owner
        self._fds: dict[int, object] = {}
        self._delayed: list[object] = [
            {"when": 1, "command": "must-not-execute-after-stop"}
        ]
        self._mousePosition: dict[str, float] = {"x": 0.75, "y": -0.5}
        self._controller = Controller(owner.directory, owner.log)
        self._sources = (
            [Source(owner.directory / "source", owner.log)] if owner.sources else []
        )
        self._uinput: Target | None = None
        owner.constructed = self
        try:
            self._uinput = owner.evdev.UInput(events=owner.events, name="evmapy")
        except NoTargetError:
            owner.log.append("stock-warning")
        if owner.repeat:
            owner.evdev.UInput(events=owner.events, name="evmapy")
        if owner.partial:
            message = "partial stock constructor"
            raise RuntimeError(message)
        for source in self.devices:
            self._fds[source.fileno()] = source
        self._fds[self._controller.fileno()] = self._controller

    @property
    def devices(self) -> list[Source]:
        """Return sources actually admitted by this modeled constructor."""
        return self._sources

    @property
    def target(self) -> Target | None:
        """Return the target retained by the modeled stock constructor."""
        return self._uinput

    def is_neutral(self) -> bool:
        """Observe cancellation of delayed actions and pointer movement."""
        return not self._delayed and self._mousePosition == {"x": 0, "y": 0}

    def retained_descriptors(self) -> list[int]:
        """List the current source and controller FDs for close observations."""
        return [
            *(source.fileno() for source in self.devices),
            self._controller.fileno(),
        ]

    def detach_failed_descriptors(self) -> list[int]:
        """Transfer failed-constructor descriptors to the lifecycle owner."""
        return [
            *(source.fileno() for source in self.devices),
            self._controller.detach(),
        ]

    def _run(self) -> None:
        self.run_turn()

    def run_turn(self) -> None:
        """Run the modeled stock loop; executable fixtures can model blocking."""
        self.owner.log.append("stock-run")
        raise Terminated


class Stock:
    """Fresh stock constructor factory with explicit failure conditions."""

    SIGTERMReceivedException = Terminated

    def __init__(self, directory: Path, evdev: Evdev, log: list[str]) -> None:
        """Configure one fresh modeled generation."""
        self.directory = directory
        self.evdev = evdev
        self.log = log
        self.events: dict[int, list[int]] = {2: [0, 1, 8], 1: [57]}
        self.sources = True
        self.repeat = False
        self.partial = False
        self.constructed: Mux | None = None
        self.failed_descriptors: list[int] = []

    def Multiplexer(self) -> Mux:  # noqa: N802 - actual stock API.
        """Construct a fresh modeled stock object, never a reused target."""
        try:
            mux = Mux(self)
        except RuntimeError:
            partial = self.constructed
            if partial is None:
                raise
            self.failed_descriptors = partial.detach_failed_descriptors()
            raise
        self.constructed = mux
        return mux


def receive(channel: socket.socket) -> dict[str, object]:
    """Read a child receipt through its actual packet boundary."""
    value: dict[str, object] = json.loads(channel.recv(65536))
    return value


def prepare(directory: Path) -> None:
    """Create only ordinary modeled creator/source/reader files."""
    for name in ("uinput", "source", "reader"):
        (directory / name).write_bytes(b"modeled device, not a kernel input node")


class KernelView:
    """Model only kernel identity syscalls during output corroboration."""

    def __init__(self, target: Target, *, foreign: bool = False) -> None:
        """Select the retained target and optional foreign-reader identity."""
        self.target = target
        self.foreign = foreign

    def makedev(self, major: int, minor: int) -> int:
        """Use real Linux device-number encoding for modeled identities."""
        return os.makedev(major, minor)

    def fstat(self, descriptor: int) -> os.stat_result:
        """Return ordinary inode identity with modeled character-device fields."""
        original = os.fstat(descriptor)
        creator = descriptor == self.target.fd
        values = list(original)
        values[0] = 0o020600
        values[3] = 0 if creator else 1
        if not creator and self.foreign:
            values[1] += 1
        return os.stat_result(
            values, {"st_rdev": os.makedev(10, 223) if creator else os.makedev(13, 91)}
        )

    def stat(self, path: str, *, follow_symlinks: bool) -> os.stat_result:
        """Return the modeled target's path identity without touching /dev."""
        del path, follow_symlinks
        if self.target.device is None:
            message = "missing modeled reader"
            raise AssertionError(message)
        original = os.fstat(self.target.device.fd)
        values = list(original)
        values[0] = 0o020600
        return os.stat_result(values, {"st_rdev": os.makedev(13, 91)})


def lifecycle(
    *, directory: Path, channel: socket.socket, descriptor: int, log: list[str]
) -> tuple[input_worker_lifecycle.StockLifecycle, Evdev, Stock]:
    """Assemble the production lifecycle with modeled stock libraries."""
    evdev = Evdev(directory, log)
    stock = Stock(directory, evdev, log)
    owner = input_worker_lifecycle.StockLifecycle(
        channel=channel, directory=descriptor, evdev=evdev, stock=stock
    )
    return owner, evdev, stock
