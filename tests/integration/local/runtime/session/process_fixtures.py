"""Own isolated process supervisors and harmless long-lived fixture commands."""

import shutil
import time
from collections.abc import Iterator

import pytest

from batocera_gow.runtime.session import process as session_process


@pytest.fixture
def supervisor() -> Iterator[session_process.ProcessSupervisor]:
    """Reap all fixture-owned process groups even after an assertion fails."""
    owner = session_process.ProcessSupervisor(
        session_process.launch_process, time.monotonic, time.sleep
    )
    try:
        yield owner
    finally:
        owner.close()


@pytest.fixture
def sleep_command() -> list[str]:
    """Resolve the harmless long-lived executable used by ownership fixtures."""
    executable = shutil.which("sleep")
    assert executable is not None
    return [executable, "60"]
