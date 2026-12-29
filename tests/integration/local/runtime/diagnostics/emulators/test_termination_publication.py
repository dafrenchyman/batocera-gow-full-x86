"""Test termination publication."""

import json
import select as io_select
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)

from .media_resources import HELPERS, PRIVATE_FILE_MODE


def test_abrupt_probe_loss_keeps_exclusive_incomplete_boundary_not_final_proof(
    tmp_path: Path,
) -> None:
    """A real killed diagnostic cannot erase its completed private observation."""
    child = subprocess.Popen(  # noqa: S603  # Fixed probe; owned evidence directory.
        [sys.executable, "-I", str(HELPERS / "retain_boundary.py"), str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert child.stdout is not None
        assert io_select.select([child.stdout], [], [], 5)[0]
        assert child.stdout.readline() == b"retained\n"
        path = tmp_path / "emulator-before-chord.json"
        data = path.read_bytes()
        observation = record(json.loads(data))
        assert observation["status"] == "incomplete"
        assert record(observation["probe"])["pid"] == child.pid
        assert observation["emulator"] is None
        assert observation["launcher"] is None
        assert (
            record(record(observation["observations"])["native_device_consumption"])[
                "status"
            ]
            == "untested"
        )
        child.kill()
        assert child.wait(timeout=5) < 0
        assert path.read_bytes() == data
        assert path.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
        assert b"synthetic-private-exception-path" not in data
        assert not (tmp_path / "emulator-probe.json").exists()
        assert not path.with_name(path.name + ".partial").exists()
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        for stream in (child.stdin, child.stdout, child.stderr):
            if stream is not None:
                stream.close()


@pytest.mark.parametrize(
    ("variant", "kind", "status", "reason"),
    [
        ("normal", "exited", "classified", None),
        ("signal", "signaled", "classified", None),
        ("malformed", "unavailable", "rejected", "malformed-launcher-record"),
        ("trailing", "unavailable", "rejected", "trailing-output"),
        ("logging", "unavailable", "rejected", "logging-error"),
        ("no-eof", "unavailable", "stream-unavailable", None),
    ],
)
def test_termination_diagnostics_survive_final_and_incomplete_publication(
    tmp_path: Path, variant: str, kind: str, status: str, reason: str | None
) -> None:
    """Real pipes/pidfds distinguish rejected bytes from unavailable streams."""
    output = (
        b"2026-10-29 12:00:00,000 INFO (emulatorlauncher.py:624):launch "
        b"Batocera version: 43.1\n"
    )
    if variant == "signal":
        output += (
            b"2026-10-29 12:00:00,000 DEBUG (emulatorlauncher.py:683):launch "
            b"Emulator terminated by signal (Terminated: 15)\n"
        )
    elif variant == "malformed":
        output += b"private-title-secret emulatorlauncher.py malformed\n"
    output += (
        b"2026-10-29 12:00:00,000 DEBUG (emulatorlauncher.py:686):launch "
        b"Exiting configgen with status 0\n"
    )
    if variant == "trailing":
        output += b"private-title-secret trailing output\n"
    elif variant == "logging":
        output += (
            b"--- Logging error ---\nTraceback (most recent call last):\n"
            b'  File "/usr/lib/python3.12/logging/__init__.py", line 1160, in emit\n'
            b'  File "/usr/lib/python3.12/logging/__init__.py", line 999, in format\n'
            b'  File "/usr/lib/python3.12/logging/__init__.py", line 703, in format\n'
            b'  File "/usr/lib/python3.12/logging/__init__.py", '
            b"line 392, in getMessage\n"
            b"TypeError: not all arguments converted during string formatting\n"
            b"Call stack:\n"
            b'  File "/usr/lib/python3.12/site-packages/configgen/'
            b'emulatorlauncher.py", line 596, in runCommand\n'
            b"Message: 'private-title-secret'\nArguments: ('private-title-secret',)\n"
        )
    completed = subprocess.run(  # noqa: S603  # Fixed probe; synthetic log bytes.
        [
            sys.executable,
            "-I",
            str(HELPERS / "observe_termination.py"),
            str(tmp_path),
            output.hex(),
            variant,
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    final = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    termination = record(final["termination_observation"])
    ended = record(termination["emulator"])
    launcher = record(termination["launcher"])
    assert termination["mechanism"] == "pidfd-and-stock-launcher"
    assert ended["live"] is False
    pid, start = ended["pid"], ended["start"]
    assert isinstance(pid, int)
    assert pid > 1
    assert isinstance(start, int)
    assert start > 0
    assert launcher["pid"] != ended["pid"]
    assert launcher["code"] == 0
    assert final["status"] == "failed"
    assert termination["kind"] == kind
    classification = record(termination["classification"])
    assert classification["status"] == status
    assert classification["reason"] == reason
    if variant == "logging":
        assert classification["logging_error"] == {
            "status": "recognized",
            "exception": "TypeError",
            "condition": "format-arguments",
            "errno": None,
            "frames": [
                ["stdlib-stream-emit", 1160],
                ["stdlib-handler-format", 999],
                ["stdlib-message-format", 703],
                ["stdlib-message-interpolation", 392],
                ["stock-emulator-stderr-log", 596],
            ],
            "unknown_frames": False,
            "additional_markers": False,
        }
    assert termination["complete"] is (kind != "unavailable")
    stream = record(termination["private_output"])
    assert stream["overflow"] is False
    assert stream["read_failed"] is False
    assert stream["cancelled"] is False
    assert stream["eof"] is (variant != "no-eof")
    for name in ("launcher-exit", "cleanup-returned"):
        path = tmp_path / ("emulator-" + name + ".json")
        boundary = record(json.loads(path.read_bytes()))
        assert boundary["status"] == "incomplete"
        assert (
            record(boundary["observations"])["termination_observation"] == termination
        )
        assert path.stat().st_mode & 0o777 == PRIVATE_FILE_MODE
    assert record(boundary["private_output"])["cancelled"] is True
    assert "transition" not in final
    assert "private-title-secret" not in json.dumps(final)
    assert "private-title-secret" not in path.read_text(encoding="utf-8")
