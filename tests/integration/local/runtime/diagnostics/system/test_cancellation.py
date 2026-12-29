"""Preserve cancellation contracts through actual owned boundaries."""

import base64
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.diagnostics.system.evidence import ProbeEvidence
from batocera_gow.runtime.diagnostics.system.setup import SystemSetup

from .fixtures import CANCEL_OWNER, V43


def test_sigterm_owner_cannot_pass_or_run_post_cancel_action(tmp_path: Path) -> None:
    """A real signal stops the original wait, settles its child and retains bytes."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    checked = subprocess.run(  # noqa: S603 - fixed maintained signal-observer fixture.
        [sys.executable, str(CANCEL_OWNER), "cancel-owner", str(directory)],
        capture_output=True,
        timeout=4,
        check=False,
    )
    assert checked.returncode == 143, checked.stderr
    report = json.loads((directory / "fixture-result.json").read_bytes())
    assert report["fixture_only"] is True
    assert report["status"] == "failed"
    assert report["signal"] == 15
    assert report["original_failure"]["class"] == "InterruptedError"
    assert report["children"][0]["exit"] is None
    assert report["children"][0]["settled"]["exit"] == -15
    assert not (directory / "post-action").exists()
    operations = json.loads((directory / "system-operations.json").read_bytes())
    operation = operations["operations"][0]
    assert operation["status"] == "failed"
    assert (
        base64.b64decode(operation["stdout"]["bytes_base64"])
        == b"child stdout\x00\xff\n"
    )
    assert (
        base64.b64decode(operation["stderr"]["bytes_base64"])
        == b"original child stderr\x00\xfe\n"
    )
    assert operation["stdout"]["eof"] is True
    assert operation["stderr"]["eof"] is True


def test_signal_after_action_return_refuses_pass_and_next_body_action(
    tmp_path: Path,
) -> None:
    """Both completion and entry boundaries honor the first real termination."""
    directory = tmp_path / "evidence"
    directory.mkdir(mode=0o700)
    evidence = ProbeEvidence(directory)
    setup = SystemSetup(V43, evidence)
    setup.supervisor.install_signals()
    sentinel = tmp_path / "post-action"
    try:
        with pytest.raises(InterruptedError):
            evidence.run(
                "cancel-at-completion", lambda: os.kill(os.getpid(), signal.SIGTERM)
            )
        os.kill(os.getpid(), signal.SIGINT)
        with pytest.raises(InterruptedError):
            evidence.run(
                "cancel-before-action", lambda: sentinel.write_bytes(b"must not run")
            )
        evidence.run("owned-cleanup", setup.supervisor.close, cleanup=True)
        assert setup.supervisor.signal_number == signal.SIGTERM
    finally:
        setup.supervisor.close()
        evidence.close()
    assert not sentinel.exists()
    operations = json.loads((directory / "system-operations.json").read_bytes())[
        "operations"
    ]
    assert [operation["status"] for operation in operations] == [
        "failed",
        "failed",
        "passed",
    ]
