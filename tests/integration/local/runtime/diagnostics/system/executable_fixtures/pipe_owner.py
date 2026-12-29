"""Maintained pipe owner process fixture with owned cleanup."""

import os
import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.selection import LEGACY_SELECTION


def pipe_owner(directory: Path, mode: str, scope: str) -> int:
    """Keep a real inherited writer alive until the command's owned cleanup."""
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(LEGACY_SELECTION, evidence)
    setup.environment = dict(os.environ)
    proc_view = directory / "proc"
    proc_view.mkdir()
    (proc_view / str(os.getpid())).symlink_to(Path("/proc") / str(os.getpid()))
    # Substitute only the admission of the private proc view, not its kernel
    # descriptor data. The local test need not create a PID namespace.
    admission = (
        nullcontext()
        if scope == "outside"
        else patch(
            "batocera_gow.runtime.diagnostics.system.census._device_free_proc",
            return_value=proc_view if scope != "missing" else directory / "missing",
        )
    )
    with admission:
        try:
            evidence.run(
                "inherited-writer",
                lambda: setup.command(
                    [
                        sys.executable,
                        str(Path(__file__).with_name("pipe_child.py")),
                        mode,
                        str(directory),
                        scope,
                    ],
                    timeout=2,
                ),
            )
        except RuntimeError:
            return 1
        finally:
            setup.supervisor.close()
            evidence.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(pipe_owner(Path(sys.argv[2]), sys.argv[3], sys.argv[4]))
