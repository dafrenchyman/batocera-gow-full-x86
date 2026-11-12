"""Drive real runtime supervisors inside the disposable process fixture."""

import os
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime import runtime


def fixture_environments(
    environment: Mapping[str, str], runtime_directory: Path
) -> tuple[dict[str, str], dict[str, str]]:
    """Keep loader setup independent of unavailable NVIDIA fixture hardware."""
    del runtime_directory
    return dict(environment), dict(environment)


def fixture_alsa_pulse() -> None:
    """Leave audio plugin discovery outside the process-lifecycle fixture."""


def main() -> int:
    """Run the selected supervisor and preserve its process exit contract."""
    runtime.HERE = Path("/project/build-assets/runtime")
    try:
        if sys.argv[1] == "frontend":
            return runtime.Frontend(
                runtime.launch_process, time.monotonic, time.sleep
            ).run(dict(os.environ), Path(os.environ["FIXTURE"]))
        with (
            patch.object(runtime, "nvidia_environments", fixture_environments),
            patch.object(runtime, "require_alsa_pulse", fixture_alsa_pulse),
        ):
            return runtime.Session(
                runtime.launch_process, time.monotonic, time.sleep
            ).run([os.environ["FRONTEND"]], dict(os.environ))
    except InterruptedError:
        return 143
    except Exception as error:  # noqa: BLE001  # Preserve the fixture CLI failure report.
        sys.stderr.write(f"{error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
