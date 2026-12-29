"""Test request failures."""

import errno
import io
import json
import signal
import subprocess
import sys
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
import batocera_gow.host.remote_payload.native.request as target_request
from batocera_gow.host.remote_payload.json_data import record, sequence
from batocera_gow.host.remote_payload.native import target
from tests.integration.local.native.observations.protocol_fixtures import (
    ProcessTranscript,
    native_request,
)


@pytest.mark.parametrize(
    "failure", ["stderr", "timeout", "os", "large", "api", "shape"]
)
def test_native_process_and_api_failures_are_bounded_and_nonsecret(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """External failures cannot become successful idle observations or leak output."""
    boundary = ProcessTranscript()
    command = ("docker", "image", "ls", "--quiet", "--no-trunc")
    boundary.outputs[command] = (
        "x" * (24 * 1024 * 1024 + 1) if failure == "large" else ""
    )
    if failure == "stderr":
        boundary.failures[command] = 2
    elif failure == "timeout":
        boundary.failures[command] = subprocess.TimeoutExpired(
            "private-command", 1, stderr="private-error"
        )
    elif failure == "os":
        boundary.failures[command] = OSError(errno.EACCES, "private-path")
    boundary.api["sessions"] = (
        {"success": False, "sessions": [], "error": "private-error"}
        if failure == "api"
        else []
    )
    request = native_request(
        tmp_path, "snapshot" if failure in {"api", "shape"} else "image_status"
    )
    monkeypatch.setattr(subprocess, "run", boundary)
    with pytest.raises(native_records.NativeError) as caught:
        target.Operations(request).dispatch()
    assert "private-" not in str(caught.value)
    assert list(tmp_path.iterdir()) == []


def test_native_json_boundary_sanitizes_os_failure_and_disarms_timer(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Keep the public error safe while the private response preserves the OS cause."""
    request = native_request(tmp_path, "image_status")
    boundary = ProcessTranscript()
    boundary.failures[("docker", "image", "ls", "--quiet", "--no-trunc")] = OSError(
        errno.EACCES, "private-path"
    )
    monkeypatch.setattr(subprocess, "run", boundary)
    # The owner of a real process alarm is the process; this in-process test borrows it.
    timers: list[float] = []
    monkeypatch.setattr(signal, "signal", lambda _signum, _handler: None)
    monkeypatch.setattr(
        signal, "setitimer", lambda _kind, seconds: timers.append(seconds)
    )
    with io.TextIOWrapper(
        io.BytesIO(json.dumps(request).encode()), encoding="utf-8"
    ) as stream:
        monkeypatch.setattr(sys, "stdin", stream)
        assert target_request.main() == 1
    output = capsys.readouterr()
    response = record(json.loads(output.out))
    assert response["ok"] is False
    assert response["operation_failure"] == {
        "category": "native",
        "code": "external-unavailable",
        "errno": None,
    }
    assert response["error"] == (
        "Native operation failed closed; "
        "inspect the reported phase and owned identities."
    )
    private = record(response["private_failure"])
    cause = record(sequence(private["causes"])[0])
    assert cause["class"] == "PermissionError"
    assert cause["errno"] == errno.EACCES
    assert "private-path" in str(cause["message"])
    assert "private-path" not in str(response["error"]) + output.err
    assert timers == [15, 20, 0]
