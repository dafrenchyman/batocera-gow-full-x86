"""Borrowed process and parent-input qualification contracts."""

import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol


class ParentInputTarget(Protocol):
    """Borrow only the selected native resources needed by the parent fixture."""

    @property
    def render_node(self) -> str | None:
        """Return the authorized render path, absent for image-only preparation."""
        ...

    @property
    def host_root(self) -> str:
        """Return the authorized installed native resource root."""
        ...

    @property
    def wolf_container(self) -> str | None:
        """Return the existing Wolf identity, absent for image-only preparation."""
        ...

    @property
    def execution_mode(self) -> str:
        """Return explicit packaged or development admission."""
        ...

    @property
    def development_snapshot(self) -> str | None:
        """Return the frozen development identity, never a source path."""
        ...

    @property
    def development_mounts(self) -> tuple[dict[str, str], ...]:
        """Return the complete generated read-only mount set."""
        ...


class ParentInputTransport(Protocol):
    """Deliver the bounded stdlib-only parent fixture request."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return the validated response without exposing private diagnostics."""
        ...


class Processes(Protocol):
    """External process boundary; argv and captured output never enter reports."""

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Path,
        environment: Mapping[str, str],
        timeout: float,
        data: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run bounded trusted argv with explicit borrowed settings and stdin."""
        ...
