"""Media selection fixtures."""

import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS


@pytest.fixture
def stock_catalog(pytestconfig: pytest.Config) -> Path:
    """Locate the public catalog independently of test-module installation paths.

    Args:
        pytestconfig: Configuration containing pytest's explicit repository root.

    Returns:
        Absolute path of the pinned stock catalog fixture.
    """
    return pytestconfig.rootpath / "tests/assets/media/stock-es_systems-v43.1.cfg"


# Keep the selection and reproduction inputs explicit at the subprocess boundary.
def select(  # noqa: PLR0913
    output: Path,
    library: Path,
    reproduction: Path,
    *,
    catalog: Path,
    required: bool = False,
    case: str = "nes-fceumm",
    profile: str = "batocera-v43.1-generic",
) -> tuple[int, dict[str, object]]:
    """Select media through an installed probe in an isolated subprocess.

    Args:
        output: New private evidence directory created for this invocation.
        library: Read-only media view whose stock system folders are inspected.
        reproduction: Existing selection identity, or an absent path for selection.
        catalog: Pinned stock system and extension declarations.
        required: Whether absence of a reproduction record must fail.
        case: Public emulator case identifier.
        profile: Explicit image selection whose stock catalog is admitted.

    Returns:
        Process status and its public JSON selection or failure result.
    """
    output.mkdir(mode=0o700)
    completed = subprocess.run(  # noqa: S603  # Fixed probe; owned fixture argv.
        [
            sys.executable,
            "-I",
            str(HELPERS / "select_media.py"),
            str(output),
            str(library),
            str(catalog),
            str(reproduction),
            "yes" if required else "no",
            case,
            profile,
        ],
        cwd=output,
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    return completed.returncode, record(json.loads(completed.stdout))
