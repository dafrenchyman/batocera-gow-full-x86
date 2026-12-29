"""Preparation contract."""

from collections.abc import Iterable
from pathlib import Path
from types import ModuleType
from typing import Protocol

from .evidence import FileIdentity
from .x11_receiver import Receiver


class PreparationOwner(Protocol):
    """Borrow only the operations and state used by this responsibility."""

    context_bytes: bytes | None

    context_identity: FileIdentity | None

    context_saved: bool

    evdev: ModuleType | None

    def new_pad(self) -> None:
        """Create the fixed root source and an app-owned stock-derived mapping."""
        ...

    original_context: dict[str, object] | None

    output: Path | None

    receiver: Receiver | None

    def record_evidence(self, extra_paths: Iterable[Path] = ()) -> None:
        """Retain independently observed stock inputs and app credentials."""
        ...

    result: dict[str, object]

    source_records: list[dict[str, object]]

    def start_evmapy(self) -> None:
        """Start existing root stock generation and qualify its real source/config."""
        ...

    def status(self) -> dict[str, object]:
        """Retain the unchanged sole-final native admission predicate."""
        ...

    stock_baseline: dict[str, bytes]

    stock_evidence: dict[str, object] | None

    stock_paths: list[Path]

    def wait_operator_gate(self, directory: Path) -> None:
        """Require the owned inspection gate before allowing any synthetic input."""
        ...

    work: Path | None

    work_identity: FileIdentity | None
