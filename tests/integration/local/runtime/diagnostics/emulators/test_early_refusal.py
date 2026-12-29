"""Test early refusal."""

import base64
import json
import subprocess
import sys
from collections.abc import (
    Mapping,
    Sequence,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
)
from batocera_gow.host.native.reports.projection import (
    selected_probe_evidence,
)
from batocera_gow.runtime.diagnostics.emulators.entrypoint import execute_probe
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.selection import (
    ImageSelection,
)
from batocera_gow.runtime.stock_contract import (
    StockContract,
)

from .resources import HELPERS
from .selection_probe_fixtures import MetadataOnlyProbe, SelectionOnlyProbe


@pytest.mark.parametrize("case", ["nes-fceumm", "xbox360-xenia-canary"])
@pytest.mark.parametrize("log_collision", [False, True])
def test_early_media_refusal_survives_actual_producer_and_host_retention(
    tmp_path: Path,
    pytestconfig: pytest.Config,
    case: str,
    *,
    log_collision: bool,
) -> None:
    """A secondary log publication failure cannot replace the media refusal."""
    if log_collision:
        (tmp_path / "selected.log").mkdir()
    reproduction = tmp_path / "requested.json"
    reproduction.write_text(
        json.dumps(
            {
                "system": "nes" if case == "nes-fceumm" else "xbox360",
                "entry": "../private.iso",
            }
        ),
        encoding="utf-8",
    )
    reproduction.chmod(0o600)
    probe = SelectionOnlyProbe(
        directory=tmp_path,
        reproduction=reproduction,
        reproduce_required=True,
        case=case,
        catalog_path=pytestconfig.rootpath
        / "tests/assets/media/stock-es_systems-v43.1.cfg",
    )
    assert execute_probe(probe) == 1
    raw = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    assert raw["status"] == "failed"
    original = record(raw["original_failure"])
    assert original["class"] == "MediaError"
    assert original["message"] == "Recorded media containment or format changed"
    assert record(raw["failure_observation"])["category"] == "media"
    assert "Recorded media containment or format changed" in sequence(raw["errors"])
    assert ("Selected emulator log unavailable" in sequence(raw["errors"])) is (
        log_collision
    )
    assert "media" not in raw
    assert "xenia_sessions" not in raw
    retained = selected_probe_evidence(raw)
    assert retained["original_failure"] == raw["original_failure"]
    assert "private.iso" not in json.dumps(retained)
    assert "xenia_sessions" not in retained
    if case == "xbox360-xenia-canary":
        malformed_pass = {**raw, "status": "passed"}
        with pytest.raises(NativeError, match="array"):
            selected_probe_evidence(malformed_pass)


def test_actual_launch_retains_early_child_refusal_and_precreation_operation(
    tmp_path: Path,
    pytestconfig: pytest.Config,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real launch owner retains an exec-time refusal without native actors."""
    roms = tmp_path / "roms"
    (roms / "nes").mkdir(parents=True)
    (roms / "nes/case.nes").write_bytes(b"synthetic local fixture")
    probe = EmulatorProbe(
        directory=tmp_path,
        roms_view=roms,
        reproduction=tmp_path / "absent-request.json",
        catalog_path=pytestconfig.rootpath
        / "tests/assets/media/stock-es_systems-v44.cfg",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    # Python rejects the real stock launcher's options immediately. This
    # exercises the owned launch/reader boundary, not stock launch acceptance.
    monkeypatch.setattr(
        StockContract, "launcher", property(lambda _self: sys.executable)
    )
    assert probe.media.select()
    failures: list[str] = []
    try:
        probe.launcher_runtime.launch(())
        child = probe.active_launcher()
        assert isinstance(child, subprocess.Popen)
        assert child.wait(timeout=2) != 0
        assert probe.launcher_output is not None
        payload = probe.launcher_output.read_complete(timeout=1)
        assert payload is not None
        assert b"Unknown option" in payload
        entered = record(
            json.loads((tmp_path / "stock-launcher-operation.json").read_bytes())
        )
        assert entered["status"] == "entered"
        assert "pid" not in entered
        operation = record(probe.result["launcher_operation"])
        assert operation["pid"] == child.pid
        assert operation["process_coverage"] in ("observed", "missed")
        state = probe.launcher_output.observation()
        reader_started = state["reader_started_monotonic"]
        operation_started = entered["started_monotonic"]
        assert isinstance(reader_started, float)
        assert isinstance(operation_started, float)
        assert reader_started <= operation_started
        probe.observation.observe_launch_failure(child.returncode)
        probe.publication.retain_launcher_output()
    finally:
        probe.cleanup.stop_owned_processes(failures)
        probe.cleanup.close_process_observers(failures)
    assert failures == []
    retained = record(
        json.loads((tmp_path / "launcher-output-private.json").read_bytes())
    )
    assert retained["launcher"] == {
        "pid": child.pid,
        "start": probe.launcher_start,
        "returncode": child.returncode,
    }
    assert base64.b64decode(str(retained["stdout_base64"])) == payload


def test_unclassified_metadata_bytes_survive_actual_failed_probe_publication(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A parser refusal cannot erase nontext bytes from either owned stream."""
    stdout_bytes = b"unrecognized version record\x00\xff\n"
    stderr_bytes = b"unmatched loader diagnosis\xff\x00\n"
    native_spawn = subprocess.Popen

    def spawn(
        _arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.Popen[bytes]:
        return native_spawn(
            [
                sys.executable,
                str(HELPERS / "runtime_evidence_child.py"),
                "metadata",
                stdout_bytes.hex(),
                stderr_bytes.hex(),
                "1",
            ],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )

    monkeypatch.setattr(subprocess, "Popen", spawn)
    probe = MetadataOnlyProbe(directory=tmp_path, case="psx-duckstation")
    assert execute_probe(probe) == 1
    raw = record(json.loads((tmp_path / "emulator-probe.json").read_bytes()))
    assert raw["status"] == "failed"
    assert record(raw["original_failure"])["class"] == "ProbeError"
    assert "backend_identity" not in raw
    retained = record(
        json.loads((tmp_path / "duckstation-metadata-private.json").read_bytes())
    )
    assert base64.b64decode(str(retained["stdout_base64"])) == stdout_bytes
    assert base64.b64decode(str(retained["stderr_base64"])) == stderr_bytes
    assert retained["returncode"] == 1
    assert retained["exit_observed"] is True
    assert retained["stdout_eof"] is True
    assert retained["stderr_eof"] is True
    assert selected_probe_evidence(raw)["original_failure"] == raw["original_failure"]
