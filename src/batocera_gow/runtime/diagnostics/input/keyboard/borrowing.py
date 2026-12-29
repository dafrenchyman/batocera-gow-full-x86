"""Borrow the keyboard diagnostic's state without owning its lifetime."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import socket
    import subprocess
    from collections.abc import Callable
    from contextlib import AbstractContextManager
    from pathlib import Path

    from batocera_gow.runtime.input.devices import UdevMonitor
    from batocera_gow.runtime.input.process_pins import OwnedProcess
    from batocera_gow.runtime.input.sources import EventNode, Source
    from batocera_gow.runtime.input.udev import UdevPublisher


class KeyboardOwner(Protocol):
    """Lend state to source, observation, evidence and ordered cleanup helpers.

    The diagnostic keeps every resource and finalizes it. Helpers update these
    same fields rather than retaining a separate copy of the lifecycle state.
    """

    binding: dict[str, object] | None
    channel: "socket.socket | None"
    check: "Callable[[], None]"
    cleanup: dict[str, object]
    client_identity: dict[str, object] | None
    compositor: "OwnedProcess"
    context_pin: dict[str, object] | None
    final: "Source"
    final_events: list[list[int]]
    final_reader: int | None
    final_receipt: dict[str, object]
    focus: dict[str, object] | None
    gid: int
    history: list[dict[str, object]]
    holder: "subprocess.Popen[bytes] | None"
    holder_pin: "OwnedProcess | None"
    holder_receipt: dict[str, object] | None
    monitor: "UdevMonitor | None"
    node: "EventNode | None"
    observations: dict[str, object]
    phase: str
    publisher: "UdevPublisher | None"
    raw_events: list[list[int]]
    reader: int | None
    role_env: dict[str, str]
    root: "Path"
    root_phases: list[dict[str, object]]
    source_receipt: dict[str, object] | None
    supervisor: "OwnedProcess"
    uid: int

    def inspection(self) -> "AbstractContextManager[None]":
        """Enter the diagnostic's existing, nestable transition inspection scope."""
        ...

    def details(self) -> dict[str, object]:
        """Observe the pinned stock keyboard service within its inspection scope."""
        ...

    def guard(self, *, force_focus: bool = False) -> None:
        """Revalidate live diagnostic authority, forcing focus observation if asked."""
        ...
