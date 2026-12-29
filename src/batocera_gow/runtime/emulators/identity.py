"""Immutable process identity joined to a caller-owned live pidfd."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ProcessIdentity:
    """A process identity pinned by a live pidfd, not a numeric PID alone."""

    pid: int
    start: int
