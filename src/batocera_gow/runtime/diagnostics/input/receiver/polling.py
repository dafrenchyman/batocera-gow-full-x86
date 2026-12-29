"""Bounded lease-aware receiver observation."""

import math
import time
from collections.abc import Callable

from batocera_gow.runtime.input.lease import input_permitted

from .evidence import TIMEOUT, ProbeError


def wait_for[T](
    description: str,
    predicate: Callable[[], T | None],
    timeout: float = TIMEOUT,
    *,
    check_permission: bool = True,
) -> T:
    """Poll for a truthy observation while preserving the native input lease.

    The predicate's successful value is returned unchanged. Timeouts are in
    seconds; pre-input inspection and armed terminal observation may disable the
    lease check, never an input-producing operation.
    """
    if not math.isfinite(timeout) or timeout < 0:
        message = "diagnostic timeout must be finite and nonnegative"
        raise ProbeError(message)
    deadline = time.monotonic() + timeout
    while True:
        if check_permission:
            input_permitted()
        value = predicate()
        if value:
            return value
        if time.monotonic() >= deadline:
            message = "timeout waiting for " + description
            raise ProbeError(message)
        time.sleep(0.025)
