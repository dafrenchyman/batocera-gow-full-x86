"""Read-only authority borrowed by shortcut generation and control operations."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import socket
    from collections.abc import Callable
    from pathlib import Path

    from batocera_gow.runtime.input.lifecycle import StockGameLifecycle
    from batocera_gow.runtime.input.process_pins import OwnedProcess
    from batocera_gow.runtime.input.sources import EventNode, Source
    from batocera_gow.runtime.input.udev import UdevPublisher

    from .grant import PrivateGrant


class CompletionAdmission(Protocol):
    """Borrow only publication and authenticated consumer admission."""

    def publish_ordinary(self) -> None:
        """Publish this generation's exact ordinary route."""
        ...

    def accept_completion(self, deadline: float) -> None:
        """Authenticate the original final daemon before the deadline."""
        ...


class GenerationAuthority(Protocol):
    """Borrow one generation's existing resources without taking their cleanup."""

    root: "Path"
    uid: int
    gid: int
    groups: list[int]
    env: dict[str, str]
    final: "Source"
    pin: "OwnedProcess | None"
    node: "EventNode | None"
    reader: int | None
    channel: "socket.socket | None"
    grant: "PrivateGrant | None"
    publisher: "UdevPublisher | None"
    events: dict[str, list[int]] | None
    receipt: dict[str, object]
    creator: int | None
    kernel_name: str | None
    generation: int
    final_identity: dict[str, object]
    cleanup_receipt: dict[str, object]

    @property
    def route(self) -> CompletionAdmission:
        """Borrow the one route publication and completion owner."""
        ...

    def guard(self) -> None:
        """Revalidate the original final and compositor authority."""
        ...

    def target_live(self) -> bool:
        """Require the pinned child and original kernel target."""
        ...

    def discover(self) -> None:
        """Discover only the target made through this generation's grant."""
        ...

    def wait_udev(self, action: str) -> None:
        """Observe this target's exact private notification."""
        ...

    def stock_details(self) -> dict[str, object]:
        """Read mappings from the original stock final daemon."""
        ...


class ControlsAuthority(Protocol):
    """Borrow session authority while controls own only pad and peer lifetimes."""

    root: "Path"
    uid: int
    gid: int
    env: dict[str, str]
    diagnostic_env: dict[str, str]
    final: "Source"
    compositor: "OwnedProcess"
    stock: "StockGameLifecycle"
    check: "Callable[[], None]"

    @property
    def active(self) -> GenerationAuthority | None:
        """Borrow the session's current generation without replacing it."""
        ...
