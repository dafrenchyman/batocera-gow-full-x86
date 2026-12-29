"""Maintained cancellation process fixture with owned cleanup."""

import os
import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.observations import failure
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.selection import LEGACY_SELECTION


def cancel_owner(directory: Path) -> int:
    """Observe real root cancellation without claiming installed-image acceptance."""
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(LEGACY_SELECTION, evidence)
    setup.environment = dict(os.environ)
    setup.supervisor.install_signals()
    report: dict[str, object] = {"fixture_only": True, "status": "failed"}
    try:
        evidence.run(
            "cancel-command",
            lambda: setup.command(
                [
                    sys.executable,
                    str(Path(__file__).with_name("command.py")),
                    "signal-parent",
                ],
                timeout=2,
            ),
        )
        (directory / "post-action").write_bytes(b"must not run")
        report["status"] = "passed"
    except InterruptedError as error:
        report["original_failure"] = failure(error)
    finally:
        setup.supervisor.close()
        report["children"] = setup.children
        report["signal"] = setup.supervisor.signal_number
        evidence.close()
        publish_json(directory / "fixture-result.json", report)
    return 128 + (setup.supervisor.signal_number or 0)


if __name__ == "__main__":
    raise SystemExit(cancel_owner(Path(sys.argv[2])))
