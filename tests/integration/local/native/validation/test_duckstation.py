"""Preserve native duckstation admission and original failure contracts."""

import dataclasses
import json
from pathlib import Path
from uuid import uuid4

import pytest

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.public_summary import public_summary
from batocera_gow.host.native.validation.duckstation import validate_duckstation
from batocera_gow.runtime.emulators.media.catalog import emulator_case, load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.validation.coordination_fixtures import execute
from tests.integration.local.native.validation.duckstation_fixtures import (
    DuckstationWorld,
    duckstation_config,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)


@pytest.mark.parametrize("diagnostic", ["none", "no-stream"])
def test_duckstation_exit_observations_do_not_replace_provider_evidence(
    tmp_path: Path, diagnostic: str
) -> None:
    """Retain Qt/SDL exit observations without mistaking them for provider proof."""
    world = DuckstationWorld(FakeClock(), diagnostic)
    coordinator, report = execute(tmp_path, world, native_config=duckstation_config())
    assert report["status"] == "failed"
    assert report["full_frontend_receiver_gate"] is False
    rows = [record(row) for row in sequence(report["cases"])]
    assert len(rows) == 1
    assert rows[0]["case_id"] == "duckstation/opengl"
    assert rows[0]["status"] == "failed"
    assert rows[0]["behavior"] == "passed"
    assert rows[0]["diagnostics"] == "failed"
    assert record(report["counts"])["passed"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert any(
        record(failure)["operation"] == "acquire-renderer-provider"
        for failure in sequence(rows[0]["diagnostic_failures"])
    )
    observed = record(rows[0]["report"])
    backend = record(observed["backend_identity"])
    assert backend["variant"] == "duckstation-qt"
    assert record(backend["reported_version"]) == {
        "argument": "-version",
        "exit_code": 1,
        "output": "DuckStation Version  ()",
        "tag": "",
        "branch": "",
    }
    assert record(backend["package_source"])["version"] == "v0.1-7294"
    assert record(observed["native_device_consumption"])["pad_device"] == [13, 78]
    private = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "psx-duckstation-selection.json"
    )
    assert private.stat().st_mode & 0o777 == 0o600
    capture = (
        coordinator.artifacts.path
        / str(record(sequence(report["cases"])[0])["artifact_directory"])
        / "psx-duckstation-emulator-before-exit.png"
    )
    assert capture.is_file()
    assert "private-title" not in json.dumps(public_summary(report))
    assert world.effects.index("release") < world.effects.index("stop_lobby")
    assert record(rows[0]["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize("condition", ["absence", "missing-bios"])
def test_duckstation_only_media_absence_is_a_nonblocking_skip(
    tmp_path: Path, condition: str
) -> None:
    """A selected disc lacking operator BIOS is a failure, not an empty library."""
    world = DuckstationWorld(FakeClock(), condition)
    _, report = execute(tmp_path, world, native_config=duckstation_config())
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == "duckstation/opengl"
    assert row["behavior"] == ("blocked" if condition == "absence" else "failed")
    assert report["status"] == ("incomplete" if condition == "absence" else "failed")
    assert row["status"] == ("blocked" if condition == "absence" else "failed")
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["blocked"] == (1 if condition == "absence" else 0)
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    observed = record(row["report"])
    assert record(observed["native_device_consumption"])["status"] == "untested"
    assert "launcher" not in sequence(row["reached_stages"])
    assert "rendered" not in sequence(row["reached_stages"])
    files = record(record(row["evidence"])["files"])
    assert "provider-prerequisites.json" in files
    assert "duckstation-provider-actor.json" not in files
    assert "emulator-before-chord.json" not in files
    if condition == "missing-bios":
        assert record(record(observed["prerequisites"])["bios"])["status"] == "missing"
        assert observed["status"] == "failed"
        assert "selection.json" in files
    else:
        assert observed["status"] == "skipped-no-media"
        assert "selection.json" not in files
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize(
    "failure",
    [
        "other-backend",
        "other-case",
        "wrong-executable",
        "missing-version",
        "unopened-pad",
        "missing-consumption",
        "pre-chord-death",
        "multiple-pads",
        "configured-index-only",
        "dialog-output",
        "wrong-environment",
    ],
)
def test_duckstation_missing_or_mismatched_backend_evidence_fails(
    tmp_path: Path, failure: str
) -> None:
    """A claimed pass cannot replace the selected stock backend's observations."""
    world = DuckstationWorld(FakeClock(), failure)
    _, report = execute(tmp_path, world, native_config=duckstation_config())
    assert report["status"] == "failed"
    row = record(sequence(report["cases"])[0])
    assert row["case_id"] == "duckstation/opengl"
    assert row["status"] == "failed"
    assert row["behavior"] == "failed"
    assert row["report"] is not None
    assert row["isolation"] is not None
    assert record(report["counts"])["passed"] == 0
    assert record(report["counts"])["skipped-no-media"] == 0
    assert report["emulator_exit_coverage"] == "No emulator exit coverage"
    assert record(row["cleanup"])["state_removed"] is True
    assert world.effects[-1] == "remove_state"


@pytest.mark.parametrize("renderer", ["OpenGL", "Vulkan"])
@pytest.mark.parametrize(
    "failure",
    [
        "none",
        "wrong-renderer",
        "missing-active-renderer",
        "wrong-active-renderer",
        "wrong-renderer-pid",
        "wrong-visual",
        "wrong-discovery",
    ],
)
def test_duckstation_variants_require_their_own_active_mode_and_correction(
    tmp_path: Path,
    renderer: str,
    failure: str,
) -> None:
    """Each renderer needs its own active mode and applicable visual correction."""
    world = DuckstationWorld(clock=FakeClock(), failure=failure, renderer=renderer)
    native_config = dataclasses.replace(
        duckstation_config(),
        selectors=(
            "duckstation/vulkan" if renderer == "Vulkan" else "duckstation/opengl",
        ),
    )
    coordinator, report = execute(tmp_path, world, native_config=native_config)
    row = record(sequence(report["cases"])[0])
    assert report["status"] == "failed"
    assert row["case_id"] == (
        "duckstation/vulkan" if renderer == "Vulkan" else "duckstation/opengl"
    )
    assert row["status"] == "failed"
    assert row["behavior"] == ("passed" if failure == "none" else "failed")
    assert row["diagnostics"] == "failed"
    if failure != "none":
        assert any(
            "selected/active renderer or Qt correction evidence differs" in text(error)
            for error in sequence(row["errors"])
        )
    assert record(row["cleanup"])["status"] == "passed"
    assert world.effects[-1] == "remove_state"
    assert (
        coordinator.artifacts.path
        / str(row["artifact_directory"])
        / (str(row["legacy_name"]) + "-selection.json")
    ).is_file()


@pytest.mark.parametrize("active", ["OpenGL", "OpenGLES", "Vulkan"])
@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "fallback",
        "xcb",
        "missing-plugin",
        "missing-fastboot",
        "visual",
        "discovery",
        "wrong-display",
        "no-surface",
        "two-surfaces",
    ],
)
def test_native_duckstation_renderer_requires_its_actual_wayland_contract(
    tmp_path: Path, active: str, fault: str
) -> None:
    """Native Qt requires its own backend and surface, not an X11 visual handoff."""
    selected = "Vulkan" if active == "Vulkan" else "OpenGL"
    clock = FakeClock()
    world = DuckstationWorld(clock, renderer=selected)
    probe = world.passing_report([])
    probe["case"] = world.case_name
    world.configure_duckstation(probe)
    backend = record(probe["backend_identity"])
    backend["package_source"] = None
    probe["backend_identity"] = backend
    bios = record(record(probe["prerequisites"])["bios"])
    bios["fast_boot"] = fault != "missing-fastboot"
    probe["prerequisites"] = {"bios": bios}
    renderer = record(probe["renderer"])
    renderer.update(
        active=active,
        visual_argument=None,
        discovery="not-run",
        qt_platform="wayland",
        qt_platform_plugin="/usr/lib/qt6/plugins/platforms/libqwayland.so",
    )
    display = record(record(probe["transition"])["stock_launch_display"])
    display.update(protocol="wayland", active_toplevel_count=1)
    if fault == "fallback":
        renderer["active"] = "OpenGL" if selected == "Vulkan" else "Vulkan"
    elif fault == "xcb":
        renderer["qt_platform"] = "xcb"
    elif fault == "missing-plugin":
        del renderer["qt_platform_plugin"]
    elif fault == "visual":
        renderer["visual_argument"] = "0x125"
    elif fault == "discovery":
        renderer["discovery"] = "live-egl-x11"
    elif fault == "wrong-display":
        display["protocol"] = "x11"
    elif fault in ("no-surface", "two-surfaces"):
        display["active_toplevel_count"] = 0 if fault == "no-surface" else 2
    probe["renderer"] = renderer
    identifier = uuid4().hex
    selection = ImageSelection("44", "v3", "stock-labwc")
    coordinator = Coordinator(
        dataclasses.replace(
            duckstation_config(),
            image_selection=selection,
            catalog=load_catalog(
                Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
            ),
            inventory=fixture_inventory(
                *emulator_case(world.case_name).inventory_paths(selection)
            ),
        ),
        world,
        clock,
        Artifacts(tmp_path, identifier),
        identifier,
    )
    try:
        if fault == "none":
            validate_duckstation(
                report=probe,
                profile=record(probe["profile"]),
                consumption=record(probe["native_device_consumption"]),
                display=display,
                settings=coordinator.config,
            )
        else:
            with pytest.raises(NativeError):
                validate_duckstation(
                    report=probe,
                    profile=record(probe["profile"]),
                    consumption=record(probe["native_device_consumption"]),
                    display=display,
                    settings=coordinator.config,
                )
    finally:
        coordinator.artifacts.close()
