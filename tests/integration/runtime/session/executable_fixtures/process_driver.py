"""Drive real runtime supervisors inside the disposable process fixture."""

import os
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.session import legacy, legacy_frontend, process


def fixture_environments(
    *, env: Mapping[str, str], runtime: Path, role: str
) -> tuple[dict[str, str], dict[str, str]]:
    """Keep loader setup independent of unavailable NVIDIA fixture hardware."""
    del runtime
    assert role == "legacy-x11"
    return dict(env), dict(env)


def fixture_alsa_pulse() -> None:
    """Leave audio plugin discovery outside the process-lifecycle fixture."""


def main() -> int:
    """Run the selected supervisor and preserve its process exit contract."""
    here = Path("/project/build-assets/runtime")
    legacy.HERE = here
    legacy_frontend.HERE = here
    try:
        if sys.argv[1] == "frontend":
            return legacy_frontend.Frontend(
                process.launch_process, time.monotonic, time.sleep
            ).run(dict(os.environ), Path(os.environ["FIXTURE"]))
        with (
            patch.object(legacy, "HOME", Path(os.environ["FIXTURE"])),
            patch.object(legacy, "nvidia_environments", fixture_environments),
            patch.object(legacy, "require_alsa_pulse", fixture_alsa_pulse),
        ):
            return legacy.LegacySession(
                process.launch_process, time.monotonic, time.sleep
            ).run([os.environ["FRONTEND"]], dict(os.environ))
    except InterruptedError:
        return 143
    except Exception as error:  # noqa: BLE001  # Preserve the fixture CLI failure report.
        sys.stderr.write(f"{error}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
