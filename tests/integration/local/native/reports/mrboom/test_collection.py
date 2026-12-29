"""Private MrBoom evidence retention and fresh independent collection."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import override
from uuid import uuid4

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.projection import selected_probe_evidence
from batocera_gow.host.native.validation.mrboom_evidence import validate_mrboom_evidence
from batocera_gow.runtime.emulators.media.catalog import emulator_case, load_catalog
from batocera_gow.runtime.integration_cases import get_case
from tests.integration.local.native.reports.mrboom.observation_fixtures import V44
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World

from .model_fixtures import STOCK_CONTENT, mrboom_probe, mutable_receipt


@pytest.mark.parametrize(
    "damage", ["none", "private-path", "duplicate", "different-schema"]
)
def test_collected_mrboom_timing_survives_private_reduction(
    tmp_path: Path, damage: str
) -> None:
    """Only the selected disposable timing stack reaches the saved reducer."""
    probe, receipt = mrboom_probe()
    path = "/userdata/system/configs/retroarch/retroarchcustom.cfg"
    private = "/userdata/system/configs/retroarch/operator-private.cfg"
    inspection = mutable_receipt(mutable_receipt(probe["session_timing"])["inspection"])
    inspection["config_files"] = (
        [path, private]
        if damage == "private-path"
        else [path, path]
        if damage == "duplicate"
        else [path]
    )
    if damage == "different-schema":
        probe["system"] = "nes"
    probe["backend_identity"] = {
        "core": "mrboom",
        "config_files": [path],
        "config_paths": [private],
        "environment": {"FIXTURE": "not retained"},
    }
    inspection["config_payload"] = {"fixture": "not retained"}

    class TimingWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            assert "emulator-probe.json" in sequence(request["files"])
            return {
                "files": {
                    "emulator-probe.json": base64.b64encode(
                        json.dumps(probe).encode()
                    ).decode(),
                },
                "stock_game_stop_receipt": receipt,
            }

    clock = FakeClock()
    run_id = "2" * 32
    artifacts = Artifacts(tmp_path / "evidence", run_id)
    try:
        coordinator = Coordinator(
            config=dataclasses.replace(
                config(),
                selectors=("mrboom/wayland",),
                image_selection=V44,
                catalog=load_catalog(
                    Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
                ),
            ),
            transport=TimingWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id=run_id,
        )
        case = NativeCase(
            name="mrboom-mrboom",
            case_id=run_id + "-mrboom-mrboom",
            token=uuid4().hex,
            payload={},
            runner={},
            canonical_id="mrboom/wayland",
        )
        assert not collect(coordinator=coordinator, case=case, deadline=10)
        retained_path = artifacts.path / "mrboom-mrboom-emulator-probe.json"
        retained_bytes = retained_path.read_bytes()
        assert private.encode() not in retained_bytes
        assert b"not retained" not in retained_bytes
        retained = record(json.loads(retained_bytes))
        assert retained["backend_identity"] == {"core": "mrboom"}
        timing = record(record(retained["session_timing"])["inspection"])
        if damage == "none":
            assert timing["config_files"] == [path]
            assert (
                len(
                    validate_mrboom_evidence(
                        probe=retained,
                        receipt=receipt,
                        stock_inventory={STOCK_CONTENT: {"path": STOCK_CONTENT}},
                        geometry=(1, 1),
                        refresh=60,
                        display="wayland",
                    )
                )
                == 4
            )
        else:
            assert "config_files" not in timing
    finally:
        artifacts.close()


@pytest.mark.parametrize("observer_failure", [False, True])
def test_collection_cannot_reuse_a_stale_independent_hook_pass(
    tmp_path: Path,
    *,
    observer_failure: bool,
) -> None:
    """A final report needs a fresh independent root read even after an earlier pass."""

    class ReceiptReadWorld(World):
        @override
        def request(
            self,
            value: dict[str, object],
            timeout: float,
        ) -> dict[str, object]:
            assert value["action"] == "collect"
            assert timeout > 0
            return {
                "files": {
                    "emulator-probe.json": base64.b64encode(
                        b'{"status":"passed"}'
                    ).decode(),
                },
                "stock_game_stop_receipt_failure": observer_failure,
            }

    declaration = emulator_case("mrboom-mrboom")
    native_config = dataclasses.replace(
        config(),
        roots=None,
        selectors=("mrboom/wayland",),
        image_selection=V44,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"),
            selection=V44,
        ),
        inventory={path: {"path": path} for path in declaration.inventory_paths(V44)},
    )
    artifacts = Artifacts(tmp_path / "evidence", "2" * 32)
    try:
        clock = FakeClock()
        coordinator = Coordinator(
            config=native_config,
            transport=ReceiptReadWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id="2" * 32,
        )
        coordinator.active_definition = get_case("mrboom/wayland")
        case = make_case(coordinator=coordinator, name="mrboom-mrboom")
        _, case.stock_game_stop_receipt = mrboom_probe()
        with pytest.raises(
            NativeError, match="Independent stock gameStop receipt unavailable"
        ):
            collect(coordinator=coordinator, case=case, deadline=clock.now() + 10)
        assert (artifacts.path / "mrboom-mrboom-emulator-probe.json").is_file()
    finally:
        artifacts.close()


def test_failed_mrboom_without_hook_or_forwarding_receipts_is_still_retained() -> None:
    """Failed post-ready observations stay visible without manufacturing proof."""
    failed: dict[str, object] = {
        "system": "mrboom",
        "backend": "libretro",
        "status": "failed",
        "environment": {"PRIVATE_VALUE": "not-retained"},
        "transition": {"interaction": {"observer_error": "toplevel observer lost"}},
    }
    retained = selected_probe_evidence(failed)
    assert retained["status"] == "failed"
    assert "environment" not in retained
    interaction = record(record(retained["transition"])["interaction"])
    assert interaction["observer_error"] == "toplevel observer lost"
    assert "hook_receipt" not in interaction
    assert "menu_chords" not in retained
