"""Test legacy reset."""

import os
import signal
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.configuration import HOTKEYGEN
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
)

from .global_patches import patch_original_global
from .legacy_reset_fixtures import (
    LegacyResetFixture,
    assert_unknown_daemon_reader_samples,
)


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "stale-daemon",
        "duplicate",
        "missing-release",
        "held",
        "changed-mapping",
        "wrong-helper-source",
        "helper-error",
        "changed-final",
        "fast-exit",
    ],
)
def test_legacy_live_default_check_observes_helper_and_exact_final_release(
    legacy_reset_fixture: LegacyResetFixture, fault: str
) -> None:
    """A real helper process/event pipe distinguishes live reset from file reset."""
    probe = legacy_reset_fixture.probe
    if fault != "none":
        errors = (
            (ProbeError, ProcessLookupError, FileNotFoundError)
            if fault == "fast-exit"
            else (ProbeError,)
        )
        with pytest.raises(errors):
            probe.legacy_default.legacy_live_default_check()
        helper = object_record(probe.result["legacy_reset_helper"])
        assert helper["status"] == "failed"
        if fault == "missing-release":
            partial = object_record(probe.result["legacy_live_default_observation"])
            assert partial["status"] == "incomplete"
            assert partial["events"] == legacy_reset_fixture.expected[:1]
            assert partial["expected_events"] == legacy_reset_fixture.expected
            assert_unknown_daemon_reader_samples(partial)
            assert partial["helper_returncode"] == 0
            assert partial["final_removed"] is False
            assert (
                object_record(partial["helper_source"])["source_pid"] == helper["pid"]
            )
            assert partial["device_before"] == list(legacy_reset_fixture.original)
            last = partial["last_observed_monotonic"]
            started = partial["started_monotonic"]
            assert isinstance(last, float)
            assert isinstance(started, float)
            assert last >= started
        return
    receipt = probe.legacy_default.legacy_live_default_check()
    partial = object_record(probe.result["legacy_live_default_observation"])
    assert_unknown_daemon_reader_samples(partial)
    assert receipt["kind"] == "live default-context check"
    assert receipt["events"] == legacy_reset_fixture.expected
    assert receipt["baseline_context"] == receipt["reset_context"]
    assert receipt["device_before"] == receipt["device_after"]
    assert receipt["device_before"] == list(legacy_reset_fixture.original)
    helper = object_record(receipt["helper"])
    assert helper["pid"] == int(legacy_reset_fixture.marker.read_text(encoding="utf-8"))
    argv = [sys.executable, str(legacy_reset_fixture.helper), "--send", "menu"]
    assert helper["requested_argv"] == argv
    assert helper["observed_argv"] == argv
    assert helper["parent"] == os.getpid()
    assert helper["uid"] == os.getuid()
    assert Path(str(helper["executable"])).samefile(sys.executable)
    assert helper["returncode"] == 0
    assert object_record(receipt["helper_source"])["source_pid"] == helper["pid"]
    returned_at = receipt["original_return_observed_monotonic"]
    started_at = receipt["started_monotonic"]
    assert isinstance(returned_at, float)
    assert isinstance(started_at, float)
    assert returned_at <= started_at
    assert receipt["service_retired"] is False


def test_legacy_reset_failure_retains_original_child_identity_before_refusal(
    legacy_completion_processes: tuple[
        diagnostic_probe.EmulatorProbe, subprocess.Popen[bytes], subprocess.Popen[bytes]
    ],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real wrong interpreter stays refused with its actual operands retained."""
    probe, game, launcher = legacy_completion_processes
    game.terminate()
    game.wait(timeout=2)
    (probe.directory / "launcher-return").touch()
    assert launcher.wait(timeout=2) == 0
    reader, writer = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    child = subprocess.Popen(["sleep", "30"])  # noqa: S607 - owned inert process, never stock or acceptance evidence.
    try:
        pin = OwnedProcess(child.pid)
        try:
            original = {
                "pid": child.pid,
                "parent": pin.parent,
                "start": pin.start,
                "uid": Path(f"/proc/{child.pid}").stat().st_uid,
                "executable": str(Path(f"/proc/{child.pid}/exe").resolve(strict=True)),
            }
        finally:
            pin.close()
        monkeypatch.setattr(probe.input_route, "legacy_final_reader", lambda: reader)
        patch_original_global(
            monkeypatch=monkeypatch, name="read_ioctl_bits", value=lambda **_kwargs: []
        )
        monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: child)
        with pytest.raises(ProbeError):
            probe.legacy_default.legacy_live_default_check()
        observation = object_record(probe.result["legacy_reset_helper"])
        assert {key: observation[key] for key in original} == original
        assert observation["observed_argv"] == ["sleep", "30"]
        assert observation["requested_argv"] == [
            sys.executable,
            str(HOTKEYGEN),
            "--send",
            "menu",
        ]
        assert observation["returncode_before_identity_check"] is None
        assert observation["returncode"] == -signal.SIGTERM
        assert observation["terminated_for_cleanup"] is True
        assert "legacy_stock_completion" not in probe.result
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=2)
        os.close(reader)
        os.close(writer)
