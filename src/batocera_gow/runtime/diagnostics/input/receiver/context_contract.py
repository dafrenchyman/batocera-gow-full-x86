"""Context contract."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from .evidence import FileIdentity
from .x11_receiver import Receiver


class ContextOwner(Protocol):
    """Borrow only the operations and state used by this responsibility."""

    def active_receiver(self) -> Receiver:
        """Borrow the receiver only after successful initialization."""
        ...

    canary: int

    def code(self, name: str) -> int:
        """Validate a named event constant from the actual stock evdev package."""
        ...

    def combo(self, button: int, *, pressed: bool) -> None:
        """Press Guide first, release it last, and commit one ordered frame."""
        ...

    def command(self, args: Sequence[str]) -> None:
        """Run a bounded stock command, retaining private output only on failure."""
        ...

    def context_actions(
        self, mappings: Mapping[str, object]
    ) -> dict[str, str | int | list[int]]:
        """Resolve aliases through the same stock evdev codes as hotkeygen."""
        ...

    context_barriers: list[dict[str, object]]

    context_bytes: bytes | None

    context_changed: bool

    context_failures: list[dict[str, object]]

    context_identity: FileIdentity | None

    context_saved: bool

    original_context: dict[str, object] | None

    def remember_command_failure(
        self,
        name: str,
        mappings: Mapping[str, str | list[str]],
        command_error: BaseException,
    ) -> None:
        """Retain the original context command failure in private scenario evidence."""
        ...

    def remember_context(
        self, name: str, mappings: Mapping[str, str | list[str]]
    ) -> None:
        """Store the original context and its entry identity before any mutation."""
        ...

    def require_context_ownership(self) -> None:
        """Reject in-place edits and foreign replacements before any SetContext."""
        ...
