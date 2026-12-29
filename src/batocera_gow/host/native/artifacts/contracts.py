"""Borrowed publication state shared by artifact operations, without ownership."""

import os
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol


class ArtifactBudgets(Protocol):
    """Read the publisher's existing byte ceilings without copying configuration."""

    @property
    def artifact(self) -> int:
        """Return the maximum bytes retained by one artifact."""
        ...

    @property
    def case(self) -> int:
        """Return the maximum bytes charged to one case."""
        ...

    @property
    def run(self) -> int:
        """Return the maximum bytes charged to one shared run."""
        ...

    @property
    def history(self) -> int:
        """Return the maximum bytes retained in the shared history."""
        ...


class ArtifactInventory(Protocol):
    """Borrow the original registration and mutable publication membership."""

    @property
    def registered(self) -> bool:
        """Report whether this publisher has its original ownership record."""
        ...

    @property
    def members(self) -> dict[str, object]:
        """Return the actual publication membership, not a copied inventory."""
        ...

    @property
    def registration(self) -> dict[str, object] | None:
        """Return the original admitted ownership registration when present."""
        ...

    def inventory_bytes(self, pin: os.stat_result) -> bytes:
        """Encode current membership for its pinned publication owner."""
        ...

    def run_token(self) -> object:
        """Return the registered shared run token, or no token before admission."""
        ...


class ArtifactCharges(Protocol):
    """Borrow one quota owner's lock and conservative retained-byte charges."""

    unassigned: int

    def transaction(self, owner: "ArtifactState") -> AbstractContextManager[None]:
        """Hold the original quota lock through one publication transaction."""
        ...

    def charge(self, publisher: "ArtifactState", count: int) -> None:
        """Reserve peak bytes against the publisher's original shared budgets."""
        ...

    def uncharge(self, publisher: "ArtifactState", count: int) -> None:
        """Release bytes no longer retained by the publication."""
        ...


class ArtifactState(Protocol):
    """Borrow the live publisher's descriptors and accounting, never close it.

    Allocation updates these exact handles and scans update the existing charge
    counters. The publisher alone owns their lifetime and parent relationship.
    """

    descriptor: int
    history_descriptor: int
    quota_descriptor: int
    path: Path
    pin: os.stat_result
    history_root: Path
    used: int
    case_used: dict[str, int]
    history_used: int

    @property
    def parent(self) -> "ArtifactState | None":
        """Return the actual ancestor sharing this publisher's quota owner."""
        ...

    @property
    def case_id(self) -> str | None:
        """Return the case budget inherited by this publisher."""
        ...

    @property
    def limits(self) -> ArtifactBudgets:
        """Borrow the publisher's validated byte ceilings."""
        ...

    @property
    def quota(self) -> ArtifactCharges:
        """Borrow the shared quota lock and reservation owner."""
        ...

    @property
    def retention(self) -> ArtifactInventory:
        """Borrow this publisher's original registration and membership."""
        ...
