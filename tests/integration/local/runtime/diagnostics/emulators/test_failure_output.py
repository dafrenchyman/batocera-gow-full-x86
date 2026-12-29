"""Test failure output."""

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

from .duckstation_diagnostic_fixtures import (
    DUCKSTATION_RENDERER_FAILURE,
    DUCKSTATION_STDERR_HEADER,
)
from .media_resources import HELPERS, PRIVATE_FILE_MODE


@pytest.mark.parametrize(
    "variant", ["small", "limit", "oversize", "overflow", "read-error"]
)
def test_private_output_available_snapshot_is_bounded_detached_and_needs_no_eof(
    variant: str,
) -> None:
    """A real open pipe supplies a bounded snapshot, then cleanup revokes access."""
    completed = subprocess.run(  # noqa: S603  # Fixed pipe-observation fixture.
        [sys.executable, "-I", str(HELPERS / "snapshot_output.py"), variant],
        capture_output=True,
        check=False,
        timeout=8,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    value = record(json.loads(completed.stdout))
    state = record(value["state"])
    available = variant not in ("overflow", "read-error")
    assert state["available"] is available
    assert state["eof"] is False
    assert state["cancelled"] is False
    assert state["overflow"] is (variant == "overflow")
    assert state["read_failed"] is (variant == "read-error")
    assert state["truncated"] is (variant in ("oversize", "overflow"))
    expected_size = {
        "small": 73,
        "limit": 65536,
        "oversize": 23,
        "overflow": 0,
        "read-error": 0,
    }[variant]
    assert state["snapshot_bytes"] == expected_size
    assert value["data_size"] == (state["snapshot_bytes"] if available else None)
    assert value["detached"] is True
    assert value["cleared"] is True
    closed = record(value["closed"])
    assert closed["available"] is False
    assert closed["snapshot_bytes"] == 0
    assert closed["cancelled"] is True
    assert closed["retained_bytes"] == 0
    assert b"private_snapshot_value" not in completed.stdout
    assert b"late_private_value" not in completed.stdout


def assert_frozen_startup_stream(
    diagnostic: dict[str, object], variant: str, expected_size: int
) -> None:
    """Check the public diagnostic frozen while a failed launcher's pipe is open.

    Args:
        diagnostic: Private report's reduced startup observation.
        variant: Fixture stream condition at the failure boundary.
        expected_size: Payload bytes retained after unrelated prelude clipping.
    """
    assert set(diagnostic) == {"launcher_code", "private_output", "log_observation"}
    assert diagnostic["launcher_code"] is None
    stream = record(diagnostic["private_output"])
    reduced = record(diagnostic["log_observation"])
    if variant == "unavailable":
        assert stream["available"] is False
        assert reduced["status"] == "unavailable"
        assert reduced["roles"] == []
    elif variant == "withheld":
        assert stream["available"] is True
        assert stream["snapshot_bytes"] == 0
        assert stream["eof"] is False
        assert reduced["status"] == "unmatched"
        assert reduced["roles"] == []
    else:
        assert stream["available"] is True
        assert stream["snapshot_bytes"] == expected_size
        assert stream["truncated"] is (variant == "preamble")
        assert stream["eof"] is (variant == "eof")
        assert stream["cancelled"] is False
        assert stream["overflow"] is False
        assert reduced["status"] == "matched"
        assert reduced["roles"] == ["duckstation-software-renderer-create-failed"]
        assert reduced["partial_line"] is True
        assert reduced["truncated"] is False


@pytest.mark.parametrize("trigger", ["observe", "boundary"])
@pytest.mark.parametrize(
    "variant",
    ["pending", "delayed", "withheld", "preamble", "eof", "unavailable", "post-chord"],
)
def test_duckstation_failure_diagnostic_freezes_before_reader_cleanup(
    tmp_path: Path, variant: str, trigger: str
) -> None:
    """A dead pinned child cannot pass; its one reader need not finish to diagnose."""
    private_line = b"private_disc_path private_environment_value private_source_echo\n"
    preamble = (
        b"private_configgen_prelude\n" * 300 + b"x" * 65536 + b"\n"
        if variant == "preamble"
        else b""
    )
    output = (
        preamble
        + DUCKSTATION_STDERR_HEADER
        + DUCKSTATION_RENDERER_FAILURE
        + private_line
        + b"private_incomplete_value"
    )
    completed = subprocess.run(  # noqa: S603  # Fixed probe; synthetic log bytes.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_duckstation_failure.py"),
            str(tmp_path),
            variant,
            trigger,
        ],
        input=output,
        capture_output=True,
        check=False,
        timeout=12,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    observed = record(json.loads(completed.stdout))
    assert observed["failure"] == "TransitionError"
    assert observed["launcher_pending"] is True
    assert observed["forced"] is False
    final_path = tmp_path / "emulator-probe.json"
    final = record(json.loads(final_path.read_bytes()))
    assert final["status"] == "failed"
    assert "transition" not in final
    assert "termination_observation" not in final
    if variant == "post-chord":
        assert observed["before_cleanup"] is None
        assert "startup_failure_diagnostic" not in final
        return
    assert "chord" not in final
    diagnostic = record(final["startup_failure_diagnostic"])
    assert observed["before_cleanup"] == diagnostic
    if trigger == "boundary":
        assert observed["at_failure_boundary"] == diagnostic
    assert_frozen_startup_stream(diagnostic, variant, len(output) - len(preamble))
    retained_values = [final, diagnostic, observed]
    for name in ("failure", "cleanup-start", "cleanup-returned"):
        path = tmp_path / ("emulator-" + name + ".json")
        boundary = record(json.loads(path.read_bytes()))
        retained_values.append(boundary)
        assert boundary["status"] == "incomplete"
        assert record(boundary["emulator"])["live"] is False
        assert record(boundary["launcher"])["code"] is None
        assert (
            record(boundary["observations"])["startup_failure_diagnostic"] == diagnostic
        )
        assert path.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
    cleared = record(boundary["private_output"])
    assert cleared["cancelled"] is True
    assert cleared["retained_bytes"] == 0
    assert final_path.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
    for retained in retained_values:
        text = json.dumps(retained)
        assert "private_configgen_prelude" not in text
        assert all(
            marker not in text
            for marker in (
                "private_disc_path",
                "private_environment_value",
                "private_source_echo",
                "private_incomplete_value",
                "late_private_value",
                output.hex(),
            )
        )
