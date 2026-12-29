"""Test first use."""

import base64
import json
import signal
import subprocess
import sys
import time
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)
from batocera_gow.runtime.resources import (
    publish_json,
)

from .first_use_fixtures import assert_first_use_operation, prepare_first_use_probe
from .global_patches import patch_original_global


@pytest.mark.parametrize(
    ("timed_out", "retention_fails"), [(False, False), (True, False), (True, True)]
)
def test_first_use_retains_actual_command_clock_and_partial_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    timed_out: bool,
    retention_fails: bool,
) -> None:
    """Use an owned real child without changing the production ten-second bound."""
    probe, helper = prepare_first_use_probe(tmp_path, monkeypatch, timed_out=timed_out)
    if retention_fails:
        publish = publish_json

        def unavailable_retention(path: Path, value: dict[str, object]) -> None:
            if path.name == "xenia-first-use-private.json":
                message = "Private diagnostic destination unavailable"
                raise OSError(message)
            publish(path, value)

        patch_original_global(
            monkeypatch=monkeypatch, name="publish_json", value=unavailable_retention
        )
    before = time.monotonic()
    failure: subprocess.TimeoutExpired | None = None
    if timed_out:
        with pytest.raises(subprocess.TimeoutExpired) as raised:
            probe.xenia_run.xenia_first_use()
        failure = raised.value
        assert failure.timeout is not None
        assert 0 < failure.timeout <= 10
        assert failure.cmd == [sys.executable, str(helper)]
        assert failure.stdout == b"private helper partial output\n"
        assert failure.stderr == b"private helper diagnostic\n"
        assert "first_use" not in probe.result
    else:
        probe.xenia_run.xenia_first_use()
        assert object_record(probe.result["first_use"])["status"] == "passed"
    after = time.monotonic()
    operation = object_record(probe.result["first_use_operation"])
    assert_first_use_operation(
        operation=operation,
        helper=helper,
        before=before,
        after=after,
        timed_out=timed_out,
    )
    private_path = tmp_path / "xenia-first-use-private.json"
    if retention_fails:
        assert not private_path.exists()
        assert operation["retention_failure"] == {"category": "OSError", "errno": None}
    else:
        private = object_record(json.loads(private_path.read_bytes()))
        assert private["returncode"] == (-signal.SIGKILL if timed_out else 0)
        assert private["timed_out"] is timed_out
        assert private["stdout_truncated"] is False
        assert private["stderr_truncated"] is False
        assert private_path.stat().st_mode & 0o077 == 0
        if timed_out:
            assert failure is not None
            assert base64.b64decode(str(private["stdout_base64"])) == failure.stdout
            assert base64.b64decode(str(private["stderr_base64"])) == failure.stderr
    assert "private helper" not in json.dumps(probe.result)
