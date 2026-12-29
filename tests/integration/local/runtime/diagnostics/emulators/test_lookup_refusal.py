"""Test lookup refusal."""

import base64
import json
import signal
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    record,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .lookup_probe_fixtures import run_lookup_child


@pytest.mark.parametrize(
    ("mode", "release", "code"),
    [
        ("refused", "43.1", 250),
        ("refused", "44", 203),
        ("zero", "44", 0),
        ("signal", "44", -signal.SIGTERM),
        ("unrelated", "44", 203),
        ("echo", "44", 203),
        ("wrong-code", "44", 17),
        ("clipped", "44", 203),
        ("fallback", "44", 0),
        ("cleanup", "44", None),
    ],
)
def test_launcher_refusal_needs_original_exit_and_complete_output_before_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    release: str,
    code: int | None,
) -> None:
    """Neither a matching line nor the exit code alone proves a stock refusal."""
    selection = (
        ImageSelection("43.1", "generic", "xwayland-openbox")
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    directory = tmp_path / "producer"
    report = run_lookup_child(
        directory=directory, selection=selection, mode=mode, monkeypatch=monkeypatch
    )
    retained = record(
        json.loads((directory / "launcher-output-private.json").read_bytes())
    )
    launcher = record(retained["launcher"])
    assert launcher["returncode"] == code
    assert launcher["start"] == record(report["launcher_operation"])["start"]
    output = base64.b64decode(str(retained["stdout_base64"]), validate=True)
    if mode == "fallback":
        assert output == b"Fallback game ran\n"
    else:
        assert output.startswith(b"unclassified stdout \x00\xff\n")
    assert ("expected_refusal" in report) is (mode == "refused")
    assert "transition" not in report
    if mode == "refused":
        assert retained["stdout_eof"] is retained["stderr_eof"] is True
        assert (directory / "emulator-launcher-exit.json").is_file()
        assert record(report["cleanup"])["status"] == "passed"
    elif mode == "cleanup":
        after = record(
            json.loads(
                (directory / "launcher-output-settled-private.json").read_bytes()
            )
        )
        assert record(after["launcher"])["returncode"] == 203
        assert retained["stdout_eof"] is False
