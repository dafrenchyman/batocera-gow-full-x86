"""Typed borrowed context for transport scenarios; the fixture owns all resources."""

from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import socket
    import subprocess

    from batocera_gow.runtime.input.process_pins import OwnedProcess
    from batocera_gow.runtime.input.shortcut.service import StockShortcutService
    from tests.integration.local.runtime.input.transport.kernel import Kernel
    from tests.integration.local.runtime.input.transport.processes import Processes
    from tests.integration.local.runtime.input.transport.sources import Final


class FixtureContext(Protocol):
    """Borrow existing actors and observations without acquiring a second lifetime."""

    root: Path
    directory: Path
    mode: str
    env: dict[str, str]
    diagnostic_env: dict[str, str]
    result: dict[str, object]
    replies: list[dict[str, object]]
    kernel: "Kernel"
    processes: "Processes"
    service: "StockShortcutService"
    final: "Final"
    final_child: "subprocess.Popen[bytes]"
    compositor: "subprocess.Popen[bytes]"
    compositor_pin: "OwnedProcess"
    display_parent: "socket.socket"
    peer_bootstrap: object
    durable: Path
    endpoint: Path
    log: Path

    def duplicate(self, actor: "OwnedProcess", number: int) -> int:
        """Borrow a descriptor only from the fixture's pinned live actor."""
        ...

    def drive(
        self, value: dict[str, object], *, peer_index: int = 0
    ) -> dict[str, object]:
        """Issue one existing credentialed request within its original deadline."""
        ...

    def cleanup(self, cleanup_errors: list[BaseException]) -> dict[str, object]:
        """Observe the fixture owner's independent resource cleanup."""
        ...
