"""Borrowed native request and monotonic-clock contracts."""

import time
from typing import Protocol


class Transport(Protocol):
    """The bounded delivered-request seam, not a deployment client."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Return a validated response or fail without echoing private bytes."""
        ...


class Clock(Protocol):
    """Monotonic scheduling injected for deterministic boundary tests."""

    def now(self) -> float:
        """Return monotonic seconds."""
        ...

    def sleep(self, seconds: float) -> None:
        """Advance or wait without exceeding the caller's remaining budget."""
        ...


class SystemClock:
    """The real entrypoint's monotonic clock."""

    def now(self) -> float:
        """Return monotonic seconds."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        """Wait a bounded observation interval, never retry an assertion."""
        time.sleep(seconds)
