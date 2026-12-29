"""Resolve staged preparation through its real isolated launcher."""

import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.host.build.inputs import stage_project_inputs
from batocera_gow.runtime.selection import profile_selection


def test_installed_resolution_preparation_imports_without_host_context(
    tmp_path: Path, pytestconfig: pytest.Config
) -> None:
    """Only the staged launcher directory can supply the package to this child."""
    installed = tmp_path / "installed"
    stage_project_inputs(
        root=pytestconfig.rootpath,
        destination=installed,
        selection=profile_selection("batocera-v44-v3"),
    )
    unused_cwd = tmp_path / "unrelated"
    unused_cwd.mkdir()
    result = subprocess.run(  # noqa: S603 - fixed interpreter and staged project launcher.
        [sys.executable, "-S", str(installed / "resolution_prepare.py"), "--help"],
        cwd=unused_cwd,
        env={},
        check=False,
        capture_output=True,
        text=True,
        timeout=3,
    )
    assert result.returncode == 0, result.stderr
    assert "{prepare} target" in result.stdout
    assert result.stderr == ""
