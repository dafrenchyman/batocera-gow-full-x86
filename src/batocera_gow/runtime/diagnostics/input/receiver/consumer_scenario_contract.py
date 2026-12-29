"""Borrowed consumer scenario state and operations, without cleanup ownership."""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from .consumer_process import ConsumerProcess


class ConsumerScenarioOwner(Protocol):
    """Borrow live children and evidence while their diagnostic owns finalization."""

    consumer_backend: str
    consumers: dict[str, "ConsumerProcess"]
    consumer_cases: list[dict[str, object]]
    consumer_result: dict[str, object]
    diagnostic_finished: bool
    result: dict[str, object]

    def consumer_roles(self) -> tuple[str, str]:
        """Return the foreground and cover roles for the selected backend."""
        ...

    def new_consumer(self, role: str) -> "ConsumerProcess":
        """Launch a consumer with the diagnostic's selected producer provenance."""
        ...

    def wait_focus(
        self,
        row: dict[str, object],
        backend: str,
        *,
        focused: bool,
        budget_ns: int,
        before_ns: int | None = None,
    ) -> None:
        """Record neutral focus observations within the original absolute budget."""
        ...

    def stop_consumer(self, backend: str) -> None:
        """Close an owned consumer and retain its independent exit evidence."""
        ...

    def prepare_consumer_focus(self, name: str, row: dict[str, object]) -> None:
        """Acquire the initial or switched focus required by the named phase."""
        ...

    def wait_removed_legacy_source(
        self, *, name: str, row: dict[str, object], prepared: dict[str, object]
    ) -> None:
        """Retain the pinned legacy source exit when this phase removes it."""
        ...

    def legacy_terminal_request(
        self, row: dict[str, object], timing: dict[str, object]
    ) -> dict[str, object] | None:
        """Record the terminal fault reply or its loss during parent shutdown."""
        ...

    def observe_legacy_terminal_release(
        self,
        *,
        row: dict[str, object],
        root: dict[str, object],
        foreground: str,
        deadline: int,
        timing: dict[str, object],
    ) -> int | None:
        """Observe terminal release only before the parent receives SIGTERM."""
        ...
