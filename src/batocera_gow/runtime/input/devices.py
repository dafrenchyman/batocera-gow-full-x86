"""Observe actual udev input notifications and evdev capability bitmaps."""

import fcntl
import importlib
from typing import Protocol, runtime_checkable

from .admission import DiagnosticError


@runtime_checkable
class UdevMonitor(Protocol):
    """The actual stock pyudev monitor's small synchronous observation API."""

    def filter_by(self, subsystem: str) -> None:
        """Select only kernel input-device observations."""
        ...

    def start(self) -> None:
        """Begin the actual netlink monitor before source publication."""
        ...

    def poll(self, timeout: float) -> object:
        """Read one bounded actual udev event."""
        ...


@runtime_checkable
class ContextFactory(Protocol):
    """Construct the stock libudev context only inside the opt-in fixture."""

    def __call__(self) -> object:
        """Construct the actual installed libudev context."""
        ...


@runtime_checkable
class MonitorFactory(Protocol):
    """Construct a real udev-netlink monitor, never an event substitute."""

    def __call__(self, context: object) -> UdevMonitor:
        """Bind the actual udev netlink monitor to that context."""
        ...


def open_udev_monitor() -> UdevMonitor:
    """Start and return an input-filtered monitor on the stock udev netlink."""
    module = importlib.import_module("pyudev")
    context: object = module.Context
    monitor: object = module.Monitor.from_netlink
    if not isinstance(context, ContextFactory) or not isinstance(
        monitor, MonitorFactory
    ):
        message = "Stock udev monitor API unavailable"
        raise DiagnosticError(message)
    result = monitor(context())
    result.filter_by(subsystem="input")
    result.start()
    return result


def read_ioctl_bits(descriptor: int, request: int, size: int) -> list[int]:
    """Read set bit numbers in ascending order from an evdev ioctl response.

    ``size`` is the response length in bytes and must match the ioctl request.
    """
    data = bytearray(size)
    fcntl.ioctl(descriptor, request, data, True)  # noqa: FBT003 - ioctl's mutation flag is positional-only.
    return [index for index in range(size * 8) if data[index // 8] & (1 << (index % 8))]
