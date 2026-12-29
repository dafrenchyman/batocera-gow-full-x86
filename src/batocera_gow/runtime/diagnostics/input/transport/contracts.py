"""Borrowed production authority and fixed eight-step transport contract."""

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from batocera_gow.runtime.input.lifecycle import StockGameLifecycle
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.shortcut.controls import SessionControls
from batocera_gow.runtime.input.sources import EventNode, Source

TRANSPORT_CASES = (
    "normal-native-initial",
    "normal-x11-active",
    "normal-native-return",
    "hold-source",
    "remove-source",
    "hold-final",
    "remove-final",
    "complete",
)

RECEIPT_NAME = "transport-diagnostic.json"

MAX_RECEIPT = 65536

KEY_MENU = 139

KEY_SPACE = 57

PRIVATE_FILE_MODE = 0o600

PAIR_SIZE = 2

REMOVAL_SECONDS = 2

REMOVAL_NS = 2_000_000_000

MUTATE_IOCTL_BUFFER = True


class LegacyBroker(Protocol):
    """Borrow supervisor resources needed by the closed legacy diagnostic."""

    uid: int
    gid: int
    sources: dict[str, Source]
    acknowledged: set[str]
    worker_identity: OwnedProcess | None
    worker_ready: bool

    def discover_process(self, process: OwnedProcess, uinput: int) -> None:
        """Inspect this already admitted creator."""
        ...

    def reload(self) -> None:
        """Notify only the pinned stock daemon."""
        ...

    def revoke(self, name: str) -> None:
        """Release this source through the supervisor's reset/remove protocol."""
        ...


class DiagnosticGeneration(Protocol):
    """Borrow only the generation facts and operations used by the diagnostic."""

    @property
    def pin(self) -> OwnedProcess | None:
        """Borrow the generation's pin."""
        ...

    @property
    def child(self) -> subprocess.Popen[bytes] | None:
        """Borrow the generation's child."""
        ...

    @property
    def node(self) -> EventNode | None:
        """Borrow the generation's node."""
        ...

    @property
    def kernel_name(self) -> str | None:
        """Borrow the generation's kernel name."""
        ...

    @property
    def events(self) -> dict[str, list[int]] | None:
        """Borrow the generation's events."""
        ...

    def state(self) -> dict[str, object]:
        """Read the generation's existing raw state."""
        ...


class DiagnosticOwner(Protocol):
    """Borrow existing authority without depending on the service implementation."""

    @property
    def diagnostic_env(self) -> dict[str, str]:
        """Borrow the owner's diagnostic env."""
        ...

    @property
    def env(self) -> dict[str, str]:
        """Borrow the owner's env."""
        ...

    @property
    def compositor(self) -> OwnedProcess:
        """Borrow the owner's compositor."""
        ...

    @property
    def final(self) -> Source:
        """Borrow the owner's final."""
        ...

    @property
    def final_child(self) -> subprocess.Popen[bytes] | None:
        """Borrow the owner's final child."""
        ...

    @property
    def stock(self) -> StockGameLifecycle:
        """Borrow the owner's stock."""
        ...

    @property
    def controls(self) -> SessionControls:
        """Borrow the owner's fixed controls."""
        ...

    @property
    def root(self) -> Path:
        """Borrow the owner's root."""
        ...

    @property
    def uid(self) -> int:
        """Borrow the owner's uid."""
        ...

    @property
    def last_stop(self) -> dict[str, object]:
        """Borrow the owner's last stop."""
        ...

    @property
    def check(self) -> Callable[[], None]:
        """Borrow the owner's check."""
        ...

    @property
    def terminal_check(self) -> Callable[[], None]:
        """Borrow the owner's terminal check."""
        ...

    @property
    def removal_log(self) -> Callable[[str, str], list[str]]:
        """Borrow the owner's removal log."""
        ...

    @property
    def active(self) -> DiagnosticGeneration | None:
        """Read the current generation without replacing it."""
        ...

    def close_diagnostic_pad(self) -> None:
        """Withdraw the owner's fixed source."""
        ...

    def stop_generation(self, *, fatal: bool = False) -> None:
        """Run the owner's independent generation cleanup."""
        ...
