"""Test native library."""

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

from .media_resources import (
    HELPERS,
    PREREQUISITE_SKIP_EXIT,
    SDL_LOG_PRIORITY_CRITICAL,
    SMALL_PUBLIC_RECORD_LIMIT,
)


@pytest.mark.parametrize("candidate", ["actual", "other", "symlink"])
def test_function_mapping_not_version_or_filename_establishes_loaded_provenance(
    tmp_path: Path, candidate: str
) -> None:
    """An actual loaded C function must map the opened file, not a lookalike."""
    other = tmp_path / "libc.so.6"
    other.write_bytes(b"private lookalike library")
    if candidate == "symlink":
        link = tmp_path / "alias.so"
        link.symlink_to(other)
        other = link
    completed = subprocess.run(  # noqa: S603  # Fixed native-library observer.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_loaded_library.py"),
            candidate,
            str(other),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    value = record(json.loads(completed.stdout))
    observed = record(value["observation"])
    if candidate == "actual":
        assert observed["status"] == "mapped"
        assert observed["inventory_path"] == value["actual_path"]
    else:
        assert observed["status"] == (
            "unavailable" if candidate == "symlink" else "different-object"
        )
        assert "inventory_path" not in observed
    assert "private" not in completed.stdout
    assert str(tmp_path) not in completed.stdout


def test_stock_discovery_log_observer_is_bounded_private_and_restores_logger() -> None:
    """Real SDL logging distinguishes category/priority and restores borrowed state."""
    completed = subprocess.run(  # noqa: S603  # Fixed host SDL logging fixture.
        [sys.executable, "-I", str(HELPERS / "observe_sdl_log.py")],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    if completed.returncode == PREREQUISITE_SKIP_EXIT:
        pytest.skip("Host SDL shared library is unavailable")
    assert completed.returncode == 0, completed.stderr
    value = record(json.loads(completed.stdout))
    assert value["observed"] == {"udev_selected": True}
    assert value["forwarded"] == [[7, 5], [0, 2]]
    assert value["restored"] is True
    assert value["priority"] == SDL_LOG_PRIORITY_CRITICAL
    assert "private" not in completed.stdout
    assert len(completed.stdout) < SMALL_PUBLIC_RECORD_LIMIT
