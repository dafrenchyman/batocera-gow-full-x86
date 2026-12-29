"""Bounded clock observations for owned emulator diagnostics."""

import time


class Clock:
    """Production monotonic clock assembled by the native diagnostic entry point."""

    def now(self) -> float:
        """Return monotonic seconds for shared exit deadlines."""
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        """Sleep for a bounded observation interval in seconds."""
        time.sleep(seconds)
