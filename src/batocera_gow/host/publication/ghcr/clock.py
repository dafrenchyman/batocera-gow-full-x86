"""Original boot-clock deadlines and fixed GHCR work windows."""

import math
import re
import time
from collections.abc import Callable
from pathlib import Path

from batocera_gow.host.publication.ghcr.responses import WireError

RESUMABLE_ATTEMPT_SECONDS = 7_200
REQUEST_SECONDS = 30
EMPTY_COMMIT_SECONDS = 240

_WINDOW = 300
_WINDOWS = RESUMABLE_ATTEMPT_SECONDS // _WINDOW
_CHECKPOINT_RESERVE = 5.0

_PENDING_WRITE_RESERVE = 1.0
_BOOT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")


def boot_time() -> float:
    """Read Linux's elapsed boot time, including suspension."""
    try:
        current = time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError):
        message = "The GHCR attempt requires a readable boot clock."
        raise WireError(message) from None
    if not math.isfinite(current) or current < 0:
        message = "The GHCR boot clock returned an invalid time."
        raise WireError(message)
    return current


def boot_id() -> str:
    """Identify the boot that owns an absolute CLOCK_BOOTTIME checkpoint."""
    try:
        value = _BOOT_ID_PATH.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        message = "The GHCR attempt requires a readable boot ID."
        raise WireError(message) from None
    if not _BOOT_ID.fullmatch(value):
        message = "The GHCR boot ID is invalid."
        raise WireError(message)
    return value


class RunClock:
    """Keep fixed work windows on the original attempt's absolute clock."""

    def __init__(
        self,
        started: float,
        *,
        now: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        """Bind this clock to the recorded attempt start and time source."""
        finish = started + RESUMABLE_ATTEMPT_SECONDS
        if not math.isfinite(finish) or not 0 <= started < finish:
            message = "The GHCR attempt start time is invalid."
            raise WireError(message)
        self.started = started
        self.finish = finish
        self._last = started
        self._now = now
        self._sleep = sleep

    def now(self) -> float:
        """Read the attempt clock, refusing backwards or nonfinite samples."""
        current = self._now()
        if not math.isfinite(current) or current < self._last:
            message = "The GHCR attempt clock is unverifiable."
            raise WireError(message)
        self._last = current
        return current

    def _window_end(self, current: float) -> float:
        for window in range(1, _WINDOWS + 1):
            end = self.started + window * _WINDOW
            if current < end:
                return end
        message = "The GHCR attempt deadline expired."
        raise WireError(message)

    def request_timeout(self, *, settle: bool = False) -> float:
        """Wait for a full work slot, or take only the current settlement time."""
        if settle:
            current = self.now()
            return min(REQUEST_SECONDS, self._window_end(current) - current)
        self._work_end(REQUEST_SECONDS)
        return REQUEST_SECONDS

    def write_work_end(self, timeout: float) -> float:
        """Reserve space for a pending checkpoint and a full write request."""
        return self._work_end(timeout + _PENDING_WRITE_RESERVE)

    def write_fits(
        self, work_end: float, *, timeout: float, checkpoint_pending: bool
    ) -> bool:
        """Check that a full write still fits in the already selected window."""
        required = timeout + (_PENDING_WRITE_RESERVE if checkpoint_pending else 0.0)
        return work_end - self.now() >= required

    def _work_end(self, required: float) -> float:
        current = self.now()
        while True:
            end = self._window_end(current)
            remaining = end - current
            if remaining >= required + _CHECKPOINT_RESERVE:
                return end - _CHECKPOINT_RESERVE
            if end >= self.finish:
                message = "No full GHCR work request fits before the attempt deadline."
                raise WireError(message)
            self._sleep(remaining)
            observed = self.now()
            if observed <= current:
                message = "The GHCR attempt clock did not advance while waiting."
                raise WireError(message)
            current = observed

    def check_work(self) -> None:
        """Refuse ordinary work inside the current window's settlement reserve."""
        current = self.now()
        if self._window_end(current) - current <= _CHECKPOINT_RESERVE:
            message = "The current GHCR work window expired."
            raise WireError(message)

    def check_settled(self) -> None:
        """Refuse settlement recorded after the absolute attempt deadline."""
        self._window_end(self.now())
