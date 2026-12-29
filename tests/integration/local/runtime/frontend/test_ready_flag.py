"""Test ready flag."""

import os
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.frontend.legacy import frontend_ready_flag
from batocera_gow.runtime.input.admission import DiagnosticError


def test_stock_frontend_ready_flag_requires_real_owned_regular_file(
    tmp_path: Path,
) -> None:
    """A missing flag or symlink cannot promote a splash/process to ready."""
    flag = tmp_path / "emulationstation.ready"
    assert frontend_ready_flag(flag, os.getuid()) is None
    flag.write_text("", encoding="utf-8")
    assert frontend_ready_flag(flag, os.getuid()) is not None
    with pytest.raises(DiagnosticError):
        frontend_ready_flag(flag, os.getuid() + 1)
    flag.unlink()
    flag.symlink_to(tmp_path / "other")
    with pytest.raises(DiagnosticError):
        frontend_ready_flag(flag, os.getuid())
