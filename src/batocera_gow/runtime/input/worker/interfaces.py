"""Retained stock generation interfaces without importing stock libraries."""

import socket
from typing import Protocol, runtime_checkable


@runtime_checkable
class InputDevice(Protocol):
    """Retained actual evdev event reader."""

    fd: int
    path: str

    def capabilities(
        self, *, verbose: bool = False, absinfo: bool = True
    ) -> dict[int, list[int]]:
        """Read numeric kernel capabilities."""
        ...

    def active_keys(self) -> list[int]:
        """Read keys actually held by this kernel target."""
        ...

    def close(self) -> None:
        """Close the retained event descriptor."""
        ...


@runtime_checkable
class Target(Protocol):
    """Stock UInput result, not a replacement device."""

    fd: int
    device: InputDevice | None

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Emit a release through stock evdev's positional-only wrapper."""
        ...

    def syn(self) -> None:
        """Finish the release frame."""
        ...

    def close(self) -> None:
        """Destroy the target and close its reader."""
        ...


@runtime_checkable
class Source(Protocol):
    """Actual stock source and its retained device."""

    device: dict[str, object]
    _device: InputDevice

    def getTargetKeys(self) -> dict[str, dict[str, bool]]:  # noqa: N802 - unchanged stock API.
        """Return the admitted mapping's output union."""
        ...


@runtime_checkable
class Controller(Protocol):
    """Stock controller socket ownership."""

    _socket: socket.socket

    def cleanup(self) -> None:
        """Close and unlink the stock control socket."""
        ...


@runtime_checkable
class Multiplexer(Protocol):
    """Inspected retained paths of the unchanged stock object."""

    _uinput: Target | None
    _controller: Controller
    _delayed: list[object]
    _mousePosition: dict[str, float]  # noqa: N815 - unchanged stock attribute.
    _fds: dict[int, object]

    @property
    def devices(self) -> list[Source]:
        """Return actual admitted sources."""
        ...

    def _run(self) -> None:
        """Run unchanged processing without stock's premature target close."""
        ...


@runtime_checkable
class TargetFactory(Protocol):
    """The actual packaged evdev constructor."""

    def __call__(
        self, *, events: dict[int, list[int]], name: str, devnode: str, max_effects: int
    ) -> Target:
        """Construct the real target using only the private alias."""
        ...


@runtime_checkable
class MultiplexerFactory(Protocol):
    """Fresh stock constructor."""

    def __call__(self) -> Multiplexer:
        """Construct one current-configuration generation."""
        ...
