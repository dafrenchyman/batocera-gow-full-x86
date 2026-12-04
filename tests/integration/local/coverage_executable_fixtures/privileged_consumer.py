"""Exercise the real privileged measurement adapter with an actual UID drop."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def test_confined_application() -> None:
    """Application execution after setresuid still contributes readable private data."""
    sudo = shutil.which("sudo")
    if sudo is None:
        pytest.skip("privileged coverage consumer requires sudo")
    root = Path.cwd()
    completed = subprocess.run(  # noqa: S603 - fixed copied fixture and explicit sudo measurement grant.
        [
            sudo,
            "-n",
            "--preserve-env=COVERAGE_PROCESS_CONFIG",
            sys.executable,
            "-I",
            "-S",
            str(root / "privileged_coverage.py"),
            str(os.getuid()),
            str(os.getgid()),
            "1000",
            sys.executable,
            *(["-S"] if (root / "omit-child-site").exists() else []),
            str(root / "privileged_child.py"),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert completed.stderr == ""
    observed = json.loads(completed.stdout)
    assert observed == {"result": 2, "uids": [1000, 1000, 1000], "restore_denied": True}
