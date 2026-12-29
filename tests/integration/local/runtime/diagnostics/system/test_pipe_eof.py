"""Preserve pipe eof contracts through actual owned boundaries."""

import base64
import errno
import json
import os
import select
import sys
from pathlib import Path

import pytest

from batocera_gow.host.qualification.process import OwnedCommand

from .archive import retain_failed_probe
from .fixtures import PIPE_OWNER


@pytest.mark.parametrize(
    ("channel", "scope"),
    [
        ("stdout", "scoped"),
        ("stderr", "scoped"),
        pytest.param(
            "stderr",
            "denied",
            marks=pytest.mark.skipif(
                os.geteuid() == 0, reason="Permission control needs an ordinary UID"
            ),
        ),
        ("stderr", "outside"),
        ("stderr", "missing"),
    ],
)
def test_exited_child_with_inherited_writer_retains_original_eof_refusal(  # noqa: PLR0915 - compare original, census and settled evidence through the same retained operation.
    tmp_path: Path, channel: str, scope: str
) -> None:
    """Cleanup EOF cannot replace the failed command's pre-cleanup observation."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    owned = OwnedCommand(
        command=[
            sys.executable,
            str(PIPE_OWNER),
            "pipe-owner",
            str(directory),
            "hold-" + channel,
            scope,
        ],
        input_pipe=False,
    )
    try:
        assert owned.wait(timeout=8) == 1
    finally:
        assert owned.settle()["cleanup_complete"] is True
    expected_writer = json.loads((directory / "inherited-writer.json").read_bytes())
    retained = retain_failed_probe(directory, tmp_path / "retained")
    operation = json.loads((retained / "system-operations.json").read_bytes())[
        "operations"
    ][0]
    child = operation["children"][0]
    assert operation["status"] == "failed"
    assert child["operation"] == "inherited-writer"
    assert child["argv"][-3] == "hold-" + channel
    assert child["pid"] > 0
    assert child["start"] > 0
    assert child["exit"] == 23
    assert child["signal"] is None
    assert child["original_failure"]["message"] == (
        "System child output did not reach complete bounded EOF"
    )
    assert child["wait"]["timeout_seconds"] == 2
    assert child["wait"]["completed_monotonic"] >= child["wait"]["entered_monotonic"]
    assert child["output_wait_seconds"] == 1
    completion = child[channel + "_completion"]
    assert completion["complete"] is False
    assert completion["eof"] is False
    reader_poll = completion["reader_poll"]
    assert reader_poll["status"] == "sampled"
    assert reader_poll["mask"] & select.POLLHUP == 0
    assert reader_poll["hangup"] is False
    assert (
        completion["completed_monotonic"]
        <= reader_poll["observed_monotonic"]
        <= child["observed_monotonic"]
    )
    assert child[channel + "_eof"] is False
    assert child[channel]["eof"] is False
    assert child[channel]["original_total_unknown"] is True
    assert child[channel]["truncated"] is False
    assert child[channel]["overflow"] is False
    assert child[channel]["read_failed"] is False
    expected = (
        b"child stdout\x00\xff\n"
        if channel == "stdout"
        else b"original child stderr\x00\xfe\n"
    )
    assert base64.b64decode(child[channel]["bytes_base64"]) == expected
    assert child[channel]["observed_bytes"] == len(expected)
    assert child["settled"][channel]["eof"] is True
    assert child["settled"]["exit"] == 23
    assert operation[channel]["eof"] is True
    other = "stderr" if channel == "stdout" else "stdout"
    assert child[other + "_completion"]["complete"] is True
    assert "reader_poll" not in child[other + "_completion"]
    if channel == "stdout":
        assert (
            reader_poll["observed_monotonic"]
            <= child["stderr_completion"]["entered_monotonic"]
        )
    assert child[other + "_eof"] is True
    if scope == "outside":
        assert "pipe_writers" not in child
    else:
        census = child["pipe_writers"]
        assert census["pipes"] == {channel: expected_writer["inode"]}
        assert census["scanner_uid"] == expected_writer["uid"]
        assert census["scanner_gid"] == expected_writer["gid"]
        assert census["truncated"] is False
        assert (
            reader_poll["observed_monotonic"]
            <= census["entered_monotonic"]
            <= census["completed_monotonic"]
            <= child["settled"]["observed_monotonic"]
        )
        if scope == "missing":
            assert census["status"] == "unavailable"
            assert census["rows"] == [
                {"status": "unavailable", "operation": "list-processes", "errno": 2}
            ]
        elif scope == "denied":
            assert census["status"] == "partial"
            assert census["rows"] == [
                {
                    "status": "unavailable",
                    "operation": "inspect-process",
                    "errno": errno.EACCES,
                    "pid": expected_writer["pid"],
                    "start": expected_writer["start"],
                }
            ]
        else:
            assert census["status"] == "sampled"
            assert census["rows"] == [
                {
                    "status": "writer",
                    "channel": channel,
                    "pid": expected_writer["pid"],
                    "start": expected_writer["start"],
                    "fd": expected_writer["fd"],
                    "access": "write-only",
                }
            ]
            assert expected_writer["unrelated_fd"] != expected_writer["fd"]
