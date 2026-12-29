"""Immutable discovery and private selection records with shared media errors."""

from dataclasses import dataclass
from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import SystemRecord


class MediaError(ValueError):
    """Configuration, access or discovery failed, not missing media."""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        mismatch_fields: tuple[str, ...] = (),
    ) -> None:
        """Keep fixed refusal codes separate from private mismatched field names."""
        self.code = code
        self.mismatch_fields = mismatch_fields
        super().__init__(message)


@dataclass(frozen=True)
class Candidate:
    """An eligible entry and its complete read-only member set."""

    relative_path: str
    members: tuple[str, ...]


@dataclass(frozen=True)
class Eligibility:
    """Discovery result. Rejected incomplete sets are not launch failures."""

    stock: SystemRecord
    roms_view: Path
    candidates: tuple[Candidate, ...]
    rejected: int

    @property
    def system(self) -> str:
        """Return the stock ID without rediscovering catalog configuration."""
        return self.stock.system

    @property
    def disposition(self) -> str:
        """Distinguish selection eligibility from untested media absence."""
        return "eligible" if self.candidates else "Skipped: no compatible mounted media"


@dataclass(frozen=True)
class MediaMember:
    """Private member identity. Never include this record in public reports."""

    relative_path: str
    identity: tuple[int, int, int, int]
    size: int


@dataclass(frozen=True)
class MediaSelection:
    """Private reproducible members with an opaque shareable selection reference."""

    system: str
    entry: str
    members: tuple[MediaMember, ...]
    identity: str


class IncompleteMediaError(ValueError):
    """A supported descriptor is missing or has unusable companion metadata."""
