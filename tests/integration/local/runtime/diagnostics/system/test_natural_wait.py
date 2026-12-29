"""Preserve natural wait contracts through actual owned boundaries."""

import base64
import json
import sys
from pathlib import Path

import pytest

from batocera_gow.host.qualification.process import OwnedCommand

from .fixtures import NATURAL_OWNER


@pytest.mark.parametrize(
    ("mode", "status"),
    [
        ("natural-close", 0),
        ("already-closed", 0),
        ("still-open", 1),
        ("waiter-refused", 1),
        ("waiter-timeout", 1),
    ],
)
def test_command_natural_wait_requires_original_eof_and_independent_waiter(
    tmp_path: Path, mode: str, status: int
) -> None:
    """A declared wait can settle the exact inherited writer, but cleanup cannot."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    owned = OwnedCommand(
        command=[
            sys.executable,
            str(NATURAL_OWNER),
            "natural-owner",
            str(directory),
            mode,
        ],
        input_pipe=False,
    )
    try:
        assert owned.wait(timeout=8) == status
    finally:
        assert owned.settle()["cleanup_complete"] is True

    operation = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    leader, *followers = operation["children"]
    assert leader["exit"] == 0
    assert (
        leader["wait"]["completed_monotonic"]
        <= leader["natural_wait"]["sampled_monotonic"]
    )
    assert operation["status"] == ("failed" if status else "passed")
    if mode == "already-closed":
        assert not followers
        assert leader["natural_wait"]["status"] == "not-needed"
        assert leader["stderr_completion"]["complete"] is True
        return

    (waiter,) = followers
    assert leader["natural_wait"]["status"] == "required"
    assert leader["natural_wait"]["pipes"]["stderr"]["hangup"] is False
    assert waiter["natural_wait_for_pid"] == leader["pid"]
    assert waiter["pid"] != leader["pid"]
    assert waiter["start"] > 0
    assert waiter["wait"]["deadline_monotonic"] == leader["wait"]["deadline_monotonic"]
    assert 0 < waiter["wait"]["timeout_seconds"] < leader["wait"]["timeout_seconds"]
    assert base64.b64decode(waiter["stderr"]["bytes_base64"]) == (
        b"independent waiter stderr\n"
    )
    if mode == "waiter-timeout":
        assert waiter["exit"] is None
        assert waiter["original_failure"]["class"] == "TimeoutExpired"
        assert leader["stderr_completion"]["timeout_seconds"] == 0
        assert leader["stderr_completion"]["complete"] is False
    else:
        assert waiter["exit"] == (41 if mode == "waiter-refused" else 0)
        assert waiter["stdout_completion"]["complete"] is True
        assert waiter["stderr_completion"]["complete"] is True

    assert (
        waiter["wait"]["completed_monotonic"]
        <= leader["stderr_completion"]["entered_monotonic"]
    )
    original = base64.b64decode(leader["stderr"]["bytes_base64"])
    if mode in {"still-open", "waiter-timeout"}:
        assert original == b"registry leader stderr\n"
        assert leader["stderr_completion"]["reader_poll"]["hangup"] is False
        assert leader["stderr_eof"] is False
        assert leader["settled"]["stderr_eof"] is True
    else:
        assert original == b"registry leader stderr\nlate inherited stderr\x00\xfd\n"
        assert leader["stderr_completion"]["complete"] is True
    if mode == "waiter-refused":
        assert waiter["original_failure"]["class"] == "CalledProcessError"
