"""Scenarios contract."""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol

from batocera_gow.runtime.input.gamepad import SessionPad

from .evidence import CaseRow, FileIdentity, Gamepad, ScenarioEvidence
from .x11_receiver import Receiver


class PointerOwner(Protocol):
    """Borrow only the receiver, fixed chord and pointer-preparation operations."""

    def active_receiver(self) -> Receiver:
        """Borrow the receiver only after successful initialization."""
        ...

    def code(self, name: str) -> int:
        """Validate a named event constant from the actual stock evdev package."""
        ...

    def combo(self, button: int, *, pressed: bool) -> None:
        """Press Guide first, release it last, and commit one ordered frame."""
        ...

    def prepare_pointer_button(self) -> None:
        """Establish the owned pointer position before the unchanged click sequence."""
        ...


class ScenarioOwner(PointerOwner, Protocol):
    """Borrow only the operations and state used by this responsibility."""

    def active_pad(self) -> Gamepad | SessionPad:
        """Borrow the owner's currently admitted diagnostic pad."""
        ...

    def case(
        self,
        name: str,
        expected: Mapping[str, object],
        function: Callable[[CaseRow], None],
    ) -> CaseRow | None:
        """Run the selected receiver case through the shared scenario owner."""
        ...

    cases: list[CaseRow]

    def command_release(self, row: CaseRow, counter: Path) -> None:
        """Observe command-on-release twice, including graceful shortcut loss."""
        ...

    def context(self, name: str, mappings: Mapping[str, str | list[str]]) -> None:
        """Change only the trial's context and observe stock reload via a canary."""
        ...

    def held_chord(
        self,
        row: ScenarioEvidence,
        chord: Sequence[str],
        *,
        button: int | None = None,
        pointer: bool = False,
    ) -> None:
        """Require exact key ordering and held duration, then prove full release."""
        ...

    def loss_and_recreation(self, row: CaseRow) -> None:
        """Prove graceful source loss releases held keys and first reuse works."""
        ...

    def new_pad(self) -> None:
        """Create the fixed root source and an app-owned stock-derived mapping."""
        ...

    owned_files: dict[Path, FileIdentity]

    pad: Gamepad | SessionPad | None

    def pointer_button(self, row: CaseRow) -> None:
        """Establish the pointer with motion before the unchanged stock click."""
        ...

    def release_pad_configuration(self) -> None:
        """Let existing root clear enforce its actual generation ownership receipt."""
        ...

    def remember(self, path: Path) -> None:
        """Pin an entry allocated by this probe before later cleanup."""
        ...

    result: dict[str, object]

    selected_case: str | None

    def setup(self) -> None:
        """Admit the isolated receiver resources before creating a source or child."""
        ...

    shortcut_sysname: str

    def start_evmapy(self) -> None:
        """Start existing root stock generation and qualify its real source/config."""
        ...

    def status(self) -> dict[str, object]:
        """Retain the unchanged sole-final native admission predicate."""
        ...

    def stop_evmapy(self, *, graceful: bool = False) -> None:
        """Require actual root reaping/removal, not an application process echo."""
        ...

    def work_directory(self) -> Path:
        """Return the already allocated private scenario directory."""
        ...
