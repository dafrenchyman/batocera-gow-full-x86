"""Fixed installed app-user Winebus command entry point."""

import os
import subprocess
import sys

from batocera_gow.runtime.diagnostics.system.observations import failure
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import ImageSelection

from .actions import app_action
from .contracts import CLI_FIELDS, LIFECYCLE, LIVE, ROOT, STRUCTURAL, UPDATE


def main() -> int:
    """Run fixed installed app actions only inside this case's owned fixture tree."""
    if len(sys.argv) != CLI_FIELDS or os.getuid() == 0 or os.getuid() != os.geteuid():
        message = "Installed Wine controls require the actual unprivileged app"
        raise RuntimeError(message)
    action = sys.argv[1]
    name = action.removeprefix("validate-")
    if action not in ("baseline", *LIFECYCLE, *STRUCTURAL, *UPDATE) and not (
        action.startswith("validate-") and name in LIVE
    ):
        message = "Unknown fixed installed Wine action"
        raise ValueError(message)
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    result: dict[str, object] = {"status": "failed"}
    try:
        result = app_action(action, selection)
    except (
        ReadinessError,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        result["original_failure"] = failure(error)
    publish_json(ROOT / (action + ".json"), result)
    return 0 if result.get("status") == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
