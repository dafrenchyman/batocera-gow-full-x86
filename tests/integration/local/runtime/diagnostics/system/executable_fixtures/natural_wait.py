"""Maintained natural wait process fixture with owned cleanup."""

import os
import subprocess
import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.selection import LEGACY_SELECTION


def natural_wait_owner(directory: Path, mode: str) -> int:
    """Drive the real command boundary with an independently executing waiter."""
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(LEGACY_SELECTION, evidence)
    setup.environment = dict(os.environ)
    try:
        result = evidence.run(
            "natural-writer",
            lambda: setup.command(
                argv=[
                    sys.executable,
                    str(Path(__file__).with_name("natural_child.py")),
                    "natural-leader",
                    str(directory),
                    mode,
                ],
                timeout=2,
                natural_wait_argv=(
                    sys.executable,
                    str(Path(__file__).with_name("natural_child.py")),
                    "natural-waiter",
                    str(directory),
                    mode,
                ),
            ),
        )
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return 1
    finally:
        setup.supervisor.close()
        evidence.close()
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(natural_wait_owner(Path(sys.argv[2]), sys.argv[3]))
