"""Standalone fixtures."""

import json
import os
import subprocess
import sys
from pathlib import (
    Path,
)

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS


def standalone_launch(directory: Path, case: str, loss: str) -> dict[str, object]:
    """Exercise real process lifetime evidence with controlled native boundaries.

    Args:
        directory: Owned directory for synthetic selected media and evidence.
        case: Public standalone emulator case to exercise.
        loss: Fixture-controlled readiness loss, exit race or identity failure.

    Returns:
        Lifecycle transition or failure, process identity and chord evidence.
    """
    environment = os.environ.copy()
    environment.pop("GOW_NATIVE_LEASE", None)
    completed = subprocess.run(  # noqa: S603  # Fixed lifecycle; owned child state.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_standalone_launch.py"),
            str(directory),
            case,
            loss,
        ],
        env=environment,
        cwd=directory,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    return record(json.loads(completed.stdout))
