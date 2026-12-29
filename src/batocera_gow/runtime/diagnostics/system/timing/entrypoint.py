"""Fixed installed timing actions under the actual application identity."""

import json
import os
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.identity import HOME

from .contracts import ACTION_ARGV_COUNT, PRECEDENCE_STEPS
from .evidence import publish_control, require_timing
from .policy import run_policy_control
from .precedence import run_precedence_control


def main() -> int:
    """Expose only fixed installed controls to SystemSetup's app exec boundary."""
    if len(sys.argv) != ACTION_ARGV_COUNT or os.geteuid() == 0:
        message = "One fixed timing action under the actual app is required"
        raise ValueError(message)
    name = sys.argv[1]
    response = HOME / f".system-timing-{name}.json"
    require_timing(
        os.environ.get("GOW_SYSTEM_TIMING_RESULT") == str(response),
        "Owned timing response destination required",
    )
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    if name in PRECEDENCE_STEPS:
        with redirect_stdout(sys.stderr):
            publish_control(
                response, lambda: run_precedence_control(name=name, selection=selection)
            )
    else:
        with tempfile.TemporaryDirectory(
            prefix="gow-system-timing-", dir=HOME
        ) as temporary:
            publish_control(
                response, lambda: run_policy_control(name=name, root=Path(temporary))
            )
    sys.stdout.write(json.dumps({"action": name, "response": str(response)}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
