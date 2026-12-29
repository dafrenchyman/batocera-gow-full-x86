"""Independent DuckStation completion receipts and pre-chord refusal evidence."""

import base64
import copy
import dataclasses
import json
from pathlib import Path
from typing import override
from uuid import uuid4

import pytest

from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.runtime.emulators.media.catalog import emulator_cases, load_catalog
from batocera_gow.runtime.integration_cases import get_case
from tests.integration.local.native.reports.mrboom.model_fixtures import mrboom_probe
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.duckstation_fixtures import (
    DuckstationWorld,
    duckstation_config,
)
from tests.integration.local.native.validation.session_inputs import (
    FakeClock,
    fixture_inventory,
)
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    "failure", ["none", "missing-log", "missing-refusal", "malformed-receipt"]
)
def test_collection_preserves_required_pre_chord_refusal_evidence(
    tmp_path: Path, failure: str
) -> None:
    """Not owing a gameStop receipt does not waive the declared refusal proof."""
    case_id = "duckstation/opengl/refusal/pre-chord-death"
    fault = {"control": "pre-chord-death", "boundary": "before-chord", "applied": True}
    condition = "Pinned emulator changed or died before chord"
    probe: dict[str, object] = {
        "case": "psx-duckstation",
        "backend": "duckstation",
        "status": "failed",
        "negative_control": "pre-chord-death",
        "intentional_fault": fault,
        "original_failure": {"class": "TransitionError", "message": condition},
        "cleanup": {"status": "passed"},
        "stock_integrity": {"unchanged": True},
    }
    if failure != "missing-refusal":
        probe["expected_refusal"] = {
            "control": "pre-chord-death",
            "boundary": "before-chord",
            "status": "observed",
            "condition": condition,
        }
    encoded_probe = base64.b64encode(json.dumps(probe).encode()).decode()
    files = {"emulator-probe.json": encoded_probe}
    if failure != "missing-log":
        files["selected.log"] = base64.b64encode(b"Original launcher output\n").decode()
    response: dict[str, object] = {"files": files}
    if failure == "malformed-receipt":
        response["stock_game_stop_receipt_failure"] = {
            "operation": "read-stock-game-stop-receipt",
            "class": "JSONDecodeError",
            "message": "Malformed independent root receipt",
            "errno": None,
        }

    class RefusalWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            assert request["canonical_id"] == case_id
            return response

    clock = FakeClock()
    run_id = "2" * 32
    artifacts = Artifacts(tmp_path / "evidence", run_id)
    try:
        coordinator = Coordinator(
            config=dataclasses.replace(
                config(),
                selectors=(case_id,),
                image_selection=V44,
                catalog=load_catalog(
                    Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
                ),
                negative_control="pre-chord-death",
            ),
            transport=RefusalWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id=run_id,
        )
        case = NativeCase(
            name="psx-duckstation",
            case_id=run_id + "-psx-duckstation",
            token=uuid4().hex,
            payload={},
            runner={},
            canonical_id=case_id,
        )
        if failure == "malformed-receipt":
            with pytest.raises(NativeError, match="Independent stock gameStop receipt"):
                collect(coordinator=coordinator, case=case, deadline=10)
            receipt_failure = response["stock_game_stop_receipt_failure"]
            assert case.diagnostic_failures == [receipt_failure]
        else:
            assert not collect(coordinator=coordinator, case=case, deadline=10)
        assert case.stock_game_stop_receipt is None
        assert (artifacts.path / "psx-duckstation-emulator-probe.json").is_file()
        if failure == "none":
            admit_report(
                case=case,
                settings=coordinator.config,
                directory=coordinator.artifacts.path,
            )
        elif failure in ("missing-log", "missing-refusal"):
            with pytest.raises(NativeError, match="refusal boundary"):
                admit_report(
                    case=case,
                    settings=coordinator.config,
                    directory=coordinator.artifacts.path,
                )
    finally:
        artifacts.close()


@pytest.mark.parametrize("fault", ["none", "receipt-argv", "missing-receipt", "window"])
def test_duckstation_completion_compares_original_independent_receipts(
    tmp_path: Path, fault: str
) -> None:
    """Private actor argv must match before publication sanitizes either receipt."""
    clock = FakeClock()
    world = DuckstationWorld(clock)
    probe = world.passing_report(
        [{"path": "emulator-before-exit.png", "mechanism": "stock grim/wlr-screencopy"}]
    )
    world.configure_duckstation(probe)
    fixture, receipt = mrboom_probe()
    receipt["arguments"] = [
        "gameStop",
        "psx",
        "duckstation",
        "duckstation",
        "/userdata/roms/psx/private-title.cue",
    ]
    transition = record(probe["transition"])
    receipt["emulator"] = dict(record(transition["emulator"]), argv=["duckstation-qt"])
    receipt["launcher"] = {"pid": 30, "start": 3000, "argv": ["batocera-launch"]}
    probe["stock_completion"] = {
        "window_absent": fault != "window",
        "default_context_reset": True,
        "hook_receipt": copy.deepcopy(receipt),
    }
    probe.update(
        case=world.case_name,
        system="psx",
        backend="duckstation",
        core="duckstation",
        image_selection=V44.record(),
    )
    probe["prerequisites"] = {
        "bios": dict(record(record(probe["prerequisites"])["bios"]), fast_boot=True)
    }
    probe["backend_identity"] = dict(
        record(probe["backend_identity"]), package_source=None
    )
    probe["renderer"] = dict(
        record(probe["renderer"]),
        visual_argument=None,
        discovery="not-run",
        qt_platform="wayland",
        qt_platform_plugin="/usr/lib/qt6/plugins/platforms/libqwayland.so",
    )
    transition["stock_launch_display"] = dict(
        record(transition["stock_launch_display"]),
        protocol="wayland",
        active_toplevel_count=1,
    )
    probe["transition"] = transition
    probe["pad_discovery"] = dict(
        record(probe["pad_discovery"]),
        sdl_object={
            "status": "mapped",
            "inventory_path": "/usr/lib/libSDL2-2.0.so.0.3200.10",
        },
    )
    probe["media"] = dict(record(probe["media"]), catalog_id="44:v3:stock-catalog")
    probe["termination_observation"] = dict(
        record(probe["termination_observation"]),
        launcher_source="/usr/lib/python3.14/site-packages/batocera_launch/launch.py",
    )
    probe["native_device_consumption"] = {
        **record(fixture["native_device_consumption"]),
        **record(probe["native_device_consumption"]),
    }
    probe["chord"] = dict(
        record(probe["chord"]),
        route="session-owned-pad-stock-evmapy-stock-hotkeygen-same-final",
        ordinary_forwarding={
            "context": ["duckstation", {"exit": [56, 62]}],
            "expected_keys": [56, 62],
            "events": [[1, key, value] for value in (1, 0) for key in (56, 62)],
            "neutral": True,
            "shortcut_api_used": False,
        },
    )
    selected_case = next(
        item for item in emulator_cases(V44) if item.identifier == world.case_name
    )
    configuration = dataclasses.replace(
        duckstation_config(),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory=fixture_inventory(*selected_case.inventory_paths(V44)),
    )
    identifier = "a3" * 16
    artifacts = Artifacts(tmp_path, identifier)
    try:
        coordinator = Coordinator(
            config=configuration,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id=identifier,
        )
        coordinator.active_definition = get_case("duckstation/opengl")
        case = make_case(coordinator=coordinator, name=world.case_name)
        case.report = probe
        case.stock_game_stop_receipt = None if fault == "missing-receipt" else receipt
        if fault == "receipt-argv":
            receipt["emulator"] = dict(
                record(receipt["emulator"]), argv=["foreign-actor"]
            )
        key = case.name + "-selection.json"
        artifacts.put(key, json.dumps({"entry": "psx/private-title.cue"}).encode())
        case.captures[key] = key
        for name in ("selected.log", "emulator-before-exit.png"):
            case.captures[case.name + "-" + name] = case.name + "-" + name
        if fault == "none":
            with pytest.raises(NativeError, match="Required DuckStation provider"):
                admit_report(
                    case=case,
                    settings=coordinator.config,
                    directory=coordinator.artifacts.path,
                )
            assert case.behavior_passed is True
        else:
            with pytest.raises(NativeError, match="independent stock completion"):
                admit_report(
                    case=case,
                    settings=coordinator.config,
                    directory=coordinator.artifacts.path,
                )
    finally:
        artifacts.close()
