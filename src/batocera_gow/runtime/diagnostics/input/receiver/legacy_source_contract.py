"""Legacy source contract."""

import subprocess
from pathlib import Path
from types import ModuleType
from typing import Protocol

from batocera_gow.runtime.input.gamepad import SessionPad

from .evidence import FileIdentity, Gamepad


class SourceOwner(Protocol):
    """Borrow only the operations and state used by this responsibility."""

    def code(self, name: str) -> int:
        """Validate a named event constant from the actual stock evdev package."""
        ...

    def control_list(self) -> list[dict[str, object]] | None:
        """Borrow the finite stock control names admitted by this scenario."""
        ...

    evdev: ModuleType | None

    evmapy: subprocess.Popen[bytes] | None

    owned_files: dict[Path, FileIdentity]

    pad: Gamepad | SessionPad | None

    pad_config: Path | None

    pad_node: str

    process_records: list[dict[str, object]]

    def remember(self, path: Path) -> None:
        """Pin an entry allocated by this probe before later cleanup."""
        ...

    def remember_evmapy_entries(self) -> None:
        """Retain the exact original evmapy entries for later ownership checks."""
        ...

    result: dict[str, object]

    shortcut_sysname: str

    source_records: list[dict[str, object]]

    def status(self) -> dict[str, object]:
        """Retain the unchanged sole-final native admission predicate."""
        ...

    def work_directory(self) -> Path:
        """Return the already allocated private scenario directory."""
        ...

    def write_pad_configuration(self, event_name: str) -> None:
        """Publish one exclusive controller mapping derived from stock actions."""
        ...
