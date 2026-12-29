"""Test resolution startup."""

import errno
import importlib.util
import json
import time
from pathlib import (
    Path,
)
from types import (
    SimpleNamespace,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    Observation,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    object_record,
)
from batocera_gow.runtime.selection import (
    LEGACY_SELECTION,
    ImageSelection,
)

from .global_patches import patch_original_global
from .lifecycle.fixtures import Clock


@pytest.mark.parametrize("unavailable", ["producer", "deadline"])
def test_required_resolution_hook_keeps_actual_acquisition_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unavailable: str
) -> None:
    """The real probe/collector call cannot lose an unavailable producer or clock."""
    mode_file = tmp_path / "absent-producer.json"
    monkeypatch.setenv("GOW_SESSION_MODE_FILE", str(mode_file))
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path, image_selection=ImageSelection("44", "v3", "stock-labwc")
    )
    deadline = time.monotonic() + (2 if unavailable == "producer" else -1)
    expected = FileNotFoundError if unavailable == "producer" else TimeoutError
    with pytest.raises(expected) as caught:
        probe.capture.retain_resolution_contract(deadline)
    assert "resolution_contract" not in probe.result
    private = object_record(
        json.loads((tmp_path / "resolution-contract.json").read_bytes())
    )
    assert private["status"] == "failed"
    original = object_record(private["original_failure"])
    assert original["class"] == expected.__name__
    if unavailable == "producer":
        assert caught.value.errno == errno.ENOENT
        assert caught.value.filename == str(mode_file)
        assert original["errno"] == errno.ENOENT
        assert original["filename"] == str(mode_file)


def admit_mrboom_startup(
    probe: diagnostic_probe.EmulatorProbe, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Supply only the stock-package, media and input admission boundaries."""
    package = "configgen" if probe.stock.legacy else "batocera_launch"
    package_root = Path(probe.stock.package_root) / package
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda _name: SimpleNamespace(
            origin=str(package_root / "__init__.py"),
            submodule_search_locations=[str(package_root)],
        ),
    )
    monkeypatch.setattr(probe.integrity, "record_evidence", lambda _paths: None)
    monkeypatch.setattr(probe, "wait_permission", lambda: None)
    monkeypatch.setattr(probe, "permission", lambda: None)
    monkeypatch.setattr(probe.media, "select", lambda: True)
    monkeypatch.setattr(probe.gamepad, "create_pad", lambda: ["fixture-pad"])


@pytest.mark.parametrize(
    ("route", "outcome", "expected"),
    [
        ("44", "pending-output", ["collect", "launch", "observe"]),
        ("44", "failed", ["collect"]),
        ("44", "expired", ["collect"]),
        ("43.1", "pending-output", ["launch", "collect", "observe"]),
        ("44-checkpoint", "pending-output", ["launch", "collect", "observe"]),
        ("44-refusal", "stock-lookup-refusal", ["launch"]),
    ],
)
def test_mrboom_resolution_and_stock_launch_share_startup_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    outcome: str,
    expected: list[str],
) -> None:
    """Exercise probe orchestration at the resolution, launch and output boundaries."""
    release = "43.1" if route == "43.1" else "44"
    monkeypatch.setenv(
        "GOW_PARENT_INPUT_CHECKPOINT", "1" if route == "44-checkpoint" else "0"
    )
    selection = (
        LEGACY_SELECTION
        if release == "43.1"
        else ImageSelection("44", "v3", "stock-labwc")
    )
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        case="mrboom-mrboom",
        image_selection=selection,
        control="launcher-error" if route == "44-refusal" else "none",
    )
    clock = Clock()
    actions: list[str] = []
    deadlines: list[float] = []
    acquisition_failure = FileNotFoundError(errno.ENOENT, "producer missing")
    lookup_failure = TransitionError("stock lookup refusal")

    def collect(
        *, selection: ImageSelection, directory: Path, deadline: float
    ) -> dict[str, object]:
        assert selection == probe.stock.selection
        assert directory == tmp_path
        actions.append("collect")
        deadlines.append(deadline)
        if outcome == "failed":
            raise acquisition_failure
        clock.sleep(40 if outcome == "expired" else 3)
        return {"status": "passed"}

    def launch(arguments: list[str]) -> None:
        assert arguments == ["fixture-pad"]
        actions.append("launch")
        if outcome == "stock-lookup-refusal":
            raise lookup_failure
        clock.sleep(1)

    def observe() -> Observation:
        if "observe" not in actions:
            actions.append("observe")
            assert clock.now() == 4
        return Observation(
            emulator=None,
            alive=False,
            launcher_code=None,
            active_pid=None,
            core_loaded=False,
            rendered_content=False,
            transport_ready=False,
        )

    patch_original_global(monkeypatch=monkeypatch, name="Clock", value=lambda: clock)
    patch_original_global(
        monkeypatch=monkeypatch, name="collect_resolution_contract", value=collect
    )
    admit_mrboom_startup(probe, monkeypatch)
    monkeypatch.setattr(probe.launcher_runtime, "launch", launch)
    monkeypatch.setattr(probe.observation, "observe", observe)

    original_failure = {
        "failed": acquisition_failure,
        "stock-lookup-refusal": lookup_failure,
    }.get(outcome)
    if original_failure is not None:
        with pytest.raises(type(original_failure)) as caught:
            probe.run()
        assert caught.value is original_failure
        assert "resolution_contract" not in probe.result
    else:
        with pytest.raises(TransitionError, match="transition deadline expired"):
            probe.run()
        assert clock.now() == deadlines[0]
        assert probe.result["resolution_contract"] == {"status": "passed"}
    assert actions == expected
    expected_deadlines = {
        "44-refusal": [],
        "43.1": [41.0],
        "44-checkpoint": [41.0],
    }
    assert deadlines == expected_deadlines.get(route, [40.0])
