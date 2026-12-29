"""Bind borrowed diagnostic operations to the existing lifecycle contracts."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import Observation
from batocera_gow.runtime.diagnostics.emulators.lifecycle.mrboom import MrBoomCompletion

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Checkpoint(Protocol):
    """Preserve the public checkpoint keyword at the callback boundary."""

    def __call__(self, name: str) -> dict[str, object]:
        """Capture the named authenticated checkpoint."""
        ...


@dataclass(frozen=True)
class RuntimeOperations:
    """Borrow callbacks without owning a process, deadline or mutable probe state."""

    observe: Callable[[], Observation]
    checkpoint: Checkpoint
    guide_start: Callable[[], bool]
    permission: Callable[[], None]
    menu: Callable[[], bool]
    completion: Callable[[], MrBoomCompletion]


def runtime_operations(probe: "ProbeContext") -> RuntimeOperations:
    """Bind the current collaborators when the original lifecycle starts."""
    return RuntimeOperations(
        observe=probe.observation.observe,
        checkpoint=probe.capture.checkpoint,
        guide_start=probe.chords.guide_start,
        permission=probe.permission,
        menu=probe.chords.menu,
        completion=probe.chords.completion,
    )
