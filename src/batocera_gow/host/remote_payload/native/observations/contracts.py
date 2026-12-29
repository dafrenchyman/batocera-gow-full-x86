"""Borrowed read boundaries for target observations, never mutation authority."""

import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from batocera_gow.host.remote_payload.native.state import OwnedState


class ObservationContext(Protocol):
    """Use the original request/deadline and exact owned external query boundaries.

    Request projections are temporary and restored by their original callers.
    Observers do not own the target context, state, descriptors or child cleanup.
    """

    request: dict[str, object]
    wolf: str | None
    socket: str | None
    system_operations: list[dict[str, object]]

    def remaining(self) -> float:
        """Return the original operation's finite remaining budget."""
        ...

    def command_result(
        self, argv: list[str], data: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Retain the original bounded private command result."""
        ...

    def command(self, argv: list[str], data: str | None = None) -> str:
        """Run a fixed read-only query within the original operation budget."""
        ...

    def api(
        self, endpoint: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        """Read the current service response through the borrowed boundary."""
        ...

    def inspect_all(self) -> list[dict[str, object]]:
        """Read the complete inventory without accepting uncertain absence."""
        ...

    def owned_container(
        self, *, allow_absent: bool = False, completed_lease: bool = False
    ) -> dict[str, object]:
        """Revalidate the exact original container and its pinned state."""
        ...

    def state(self) -> OwnedState:
        """Resolve only the original request's owned state capability."""
        ...

    def verified_image(self) -> dict[str, object]:
        """Inspect the original immutable selected image."""
        ...

    def diagnostic_request(
        self,
        state: OwnedState,
        pin: dict[str, object],
        native_init: Mapping[str, object],
    ) -> dict[str, object]:
        """Build the original closed identity binding without publishing it."""
        ...

    def runtime_mounts(
        self, env: dict[str, str], mounts: list[dict[str, object]]
    ) -> tuple[Path, Path, dict[str, object] | None]:
        """Read the original service's exact runtime mounts."""
        ...
