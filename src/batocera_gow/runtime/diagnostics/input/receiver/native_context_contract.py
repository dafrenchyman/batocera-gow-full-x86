"""Native context contract."""

from collections.abc import Mapping, Sequence
from typing import Protocol


class NativeContextOwner(Protocol):
    """Borrow only the operations and state used by this responsibility."""

    def command(self, args: Sequence[str]) -> None:
        """Run a bounded stock command, retaining private output only on failure."""
        ...

    def context_actions(
        self, mappings: Mapping[str, object]
    ) -> dict[str, str | int | list[int]]:
        """Resolve aliases through the same stock evdev codes as hotkeygen."""
        ...

    context_changed: bool

    def context_file(self, state: dict[str, object]) -> dict[str, object] | None:
        """Validate root-observed full context identity and exact encoded bytes."""
        ...

    context_observation: dict[str, object] | None

    context_saved: bool

    initial_context: dict[str, object] | None

    original_context: dict[str, object] | None

    original_include_common: bool

    def persisted_value(self, observation: dict[str, object]) -> dict[str, object]:
        """Read stock44's saved context envelope without altering its pinned bytes."""
        ...

    pointer_context: dict[str, object] | None

    def require_context_ownership(self) -> None:
        """Reject in-place edits and foreign replacements before any SetContext."""
        ...

    result: dict[str, object]

    selected_case: str | None

    def stock_state(self) -> dict[str, object]:
        """Observe actual root stock generation/context state without file access."""
        ...
