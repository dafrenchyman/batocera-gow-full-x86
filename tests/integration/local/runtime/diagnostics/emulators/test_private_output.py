"""Test private output."""

import base64
import json
import subprocess
import sys
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)
from batocera_gow.runtime.emulators.output import (
    PrivateOutput,
)
from batocera_gow.runtime.selection import (
    LEGACY_SELECTION,
)

from .global_patches import patch_original_global


def assert_complete_private_output(state: dict[str, object], actual: bytes) -> None:
    """Require intact bytes and distinguish EOF from cancellation or read failure."""
    assert state["eof"] is True
    assert state["snapshot_bytes"] == len(actual)
    assert state["omitted_bytes"] == 0
    assert state["original_total_unknown"] is False
    assert state["original_failure"] is None
    assert state["truncated"] is False
    assert state["overflow"] is False
    assert state["read_failed"] is False
    assert state["cancelled"] is False


@pytest.mark.parametrize("retention_fails", [False, True])
def test_failed_mrboom_retains_private_output_before_owned_observer_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, retention_fails: bool
) -> None:
    """Keep actual complete bytes separate from public failure classifications."""
    helper = Path(__file__).with_name("probe_helpers") / "first_use_process.py"
    with subprocess.Popen(  # noqa: S603 - Maintained inert output fixture and current interpreter.
        [sys.executable, "-I", str(helper)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as child:
        assert child.stdout is not None
        output = PrivateOutput(child.stdout)
        assert child.wait(timeout=3) == 0
        actual = output.read_complete(timeout=2)
        assert actual is not None
        probe = diagnostic_probe.EmulatorProbe(
            tmp_path, case="mrboom-mrboom", image_selection=LEGACY_SELECTION
        )
        probe.launcher = child
        probe.launcher_output = output

        def unavailable_capture(_path: Path) -> dict[str, object]:
            message = "No native display exists in this fixture"
            raise OSError(message)

        def unavailable_retention(_path: Path, _value: dict[str, object]) -> None:
            message = "Private diagnostic destination unavailable"
            raise OSError(message)

        patch_original_global(
            monkeypatch=monkeypatch,
            name="capture_checkpoint",
            value=unavailable_capture,
        )
        if retention_fails:
            patch_original_global(
                monkeypatch=monkeypatch,
                name="publish_json",
                value=unavailable_retention,
            )
        failures = probe.close()
        private_path = tmp_path / "mrboom-launcher-private.json"
        settled_path = tmp_path / "launcher-output-settled-private.json"
        if retention_fails:
            assert failures == [
                "Private stock launcher retention failed",
                "Private stock launcher settlement retention failed",
            ]
            assert not private_path.exists()
            assert not settled_path.exists()
        else:
            assert failures == []
            private = object_record(json.loads(private_path.read_bytes()))
            assert base64.b64decode(str(private["stdout_base64"])) == actual
            state = object_record(private["output_state"])
            assert_complete_private_output(state, actual)
            assert private_path.stat().st_mode & 0o077 == 0
            assert private["settlement_observation"] is False
            settled = object_record(json.loads(settled_path.read_bytes()))
            assert settled["settlement_observation"] is True
            assert settled["exit_observed"] is True
            assert settled["stdout_eof"] is settled["stderr_eof"] is True
            assert base64.b64decode(str(settled["stdout_base64"])) == actual
        assert output.observation()["retained_bytes"] == 0
        assert probe.result["status"] == "failed"
        assert "decline-quickstart-browser" not in json.dumps(probe.result)
