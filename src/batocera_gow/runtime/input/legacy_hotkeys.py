"""Admit legacy stock input node generations without changing stock mappings."""

import errno
import os
import runpy
import shutil
import stat
import sys
from pathlib import Path
from types import new_class
from typing import Protocol, runtime_checkable

from batocera_gow.runtime.session.configuration import fail


@runtime_checkable
class StockInputDevice(Protocol):
    """Stock device data needed to distinguish an absent forwarded event node."""

    @property
    def device_node(self) -> str:
        """Return the stock device's absolute event-node pathname."""
        ...


class StockEventDevice(Protocol):
    """Open stock input descriptor whose registration belongs to this daemon."""

    def fileno(self) -> int:
        """Return the stock-owned open event descriptor."""
        ...

    def capabilities(self) -> object:
        """Require the kernel device to remain responsive."""
        ...

    def close(self) -> None:
        """Close only this stock-owned event descriptor."""
        ...


class StockInputPoll(Protocol):
    """Stock poll registration boundary used when a node generation changes."""

    def unregister(self, device: StockEventDevice) -> None:
        """Remove exactly the superseded device's readiness registration."""
        ...


@runtime_checkable
class StockDaemon(Protocol):
    """Stock hotkey daemon lifecycle exposed by the approved loader boundary."""

    input_devices: dict[str, StockEventDevice]
    input_devices_by_fd: dict[int, StockEventDevice]
    mappings_by_fd: dict[int, dict[int, str]]
    poll: StockInputPoll

    def run(self) -> None:
        """Process stock mappings and contexts until shutdown."""
        ...


@runtime_checkable
class StockDaemonFactory(Protocol):
    """Construct a stock daemon with permanent-mode processing."""

    def __call__(self, *, permanent: bool) -> StockDaemon:
        """Create a daemon whose lifetime belongs to this command."""
        ...


@runtime_checkable
class StockActionHandler(Protocol):
    """Unbound stock callback, preserving its mappings and context behavior."""

    def __call__(
        self, daemon: StockDaemon, action: str, device: StockInputDevice
    ) -> object:
        """Process one native device action."""
        ...


def _stock_add_is_current(daemon: StockDaemon, device: StockInputDevice) -> bool:
    """Keep one registration per live node generation before stock handles add."""
    existing = daemon.input_devices.get(device.device_node)
    if existing is None:
        return False
    descriptor = existing.fileno()
    if (
        daemon.input_devices_by_fd[descriptor] is not existing
        or descriptor not in daemon.mappings_by_fd
    ):
        fail("stock input registration is inconsistent")
    opened = os.fstat(descriptor)
    current = Path(device.device_node).stat()
    if not stat.S_ISCHR(opened.st_mode) or not stat.S_ISCHR(current.st_mode):
        fail("stock input registration is not an event device")
    identity = opened.st_dev, opened.st_ino, opened.st_rdev
    if identity == (current.st_dev, current.st_ino, current.st_rdev):
        try:
            existing.capabilities()
        except OSError as error:
            if error.errno != errno.ENODEV:
                raise
        else:
            current = Path(device.device_node).stat()
            if identity == (current.st_dev, current.st_ino, current.st_rdev):
                return True
    daemon.poll.unregister(existing)
    del daemon.input_devices_by_fd[descriptor]
    del daemon.mappings_by_fd[descriptor]
    del daemon.input_devices[device.device_node]
    existing.close()
    return False


def _stock_input_action(
    handler: StockActionHandler,
    daemon: StockDaemon,
    action: str,
    device: StockInputDevice,
) -> object:
    """Admit one generation before delegating unchanged stock input behavior."""
    try:
        if action == "add" and _stock_add_is_current(daemon, device):
            return None
        return handler(daemon, action, device)
    except FileNotFoundError as error:
        if action != "add" or error.filename != device.device_node:
            raise
        sys.stdout.write(
            "gow-full-x86: ignoring unmounted input node " + device.device_node + "\n"
        )
        sys.stdout.flush()
        return None


def run_hotkeys() -> None:
    """Load stock legacy hotkeys with generation-safe input-node admission."""
    executable = shutil.which("hotkeygen")
    if executable is None:
        fail("missing stock hotkeygen executable")
    # Stock is the approved runpy boundary; project modules use normal imports.
    native = runpy.run_path(executable)
    daemon_class: object = native.get("Daemon")
    if not isinstance(daemon_class, type):
        fail("stock hotkeygen has no Daemon class")
    handler: object = getattr(daemon_class, "_Daemon__handle_actions", None)
    if not isinstance(handler, StockActionHandler):
        fail("stock hotkeygen has no device action callback")

    def handle_actions(
        daemon: StockDaemon, action: str, device: StockInputDevice
    ) -> object:
        return _stock_input_action(handler, daemon, action, device)

    def namespace(values: dict[str, object]) -> None:
        values["_Daemon__handle_actions"] = handle_actions

    factory: object = new_class(
        "ContainerHotkeys", (daemon_class,), exec_body=namespace
    )
    if not isinstance(factory, StockDaemonFactory):
        fail("stock hotkeygen daemon cannot be constructed")
    daemon = factory(permanent=True)
    if not isinstance(daemon, StockDaemon):
        fail("stock hotkeygen daemon has no run method")
    daemon.run()
