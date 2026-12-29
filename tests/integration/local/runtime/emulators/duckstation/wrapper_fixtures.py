"""Invoke maintained DuckStation executables at their shared fixture location."""

import subprocess
import sys
from pathlib import Path

EXECUTABLE_FIXTURES = Path(__file__).with_name("executable_fixtures")


def invoke(program: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Run installed modules with a finite lifetime and inherited stock environment."""
    return subprocess.run(  # noqa: S603 - The interpreter and test program are controlled fixtures.
        [sys.executable, str(program), *arguments],
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
