"""Borrowed setup authority required by bounded system command observers."""

from collections.abc import Sequence
from typing import Protocol

from batocera_gow.runtime.session.process import ProcessSupervisor

from .evidence import ProbeEvidence


class CommandContext(Protocol):
    """Share one setup owner without importing its command assembly."""

    uid: int
    gid: int
    environment: dict[str, str]
    supervisor: ProcessSupervisor
    evidence: ProbeEvidence
    observed: dict[str, object]
    children: list[dict[str, object]]

    def check_cancelled(self) -> None:
        """Apply the setup owner's original cancellation boundary."""
        ...

    def app_argv(self, argv: Sequence[str]) -> list[str]:
        """Select the admitted application's unchanged privilege-drop command."""
        ...
