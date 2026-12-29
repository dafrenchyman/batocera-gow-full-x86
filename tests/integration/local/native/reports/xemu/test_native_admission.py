"""Native xemu surface, stock completion and private-path admission."""

import base64
import dataclasses
import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.host.native.reports.live import assemble_report, case_qualifications
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.integration_cases import get_case
from tests.integration.local.native.reports.mrboom.model_fixtures import mutable_receipt
from tests.integration.local.native.reports.xemu.native_fixtures import (
    native_xemu_fixture,
)
from tests.integration.local.native.validation.evidence_fixtures import fixture_png
from tests.integration.local.native.validation.session_world import World


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "ambiguous",
        "inactive",
        "wrong-app",
        "wrong-title",
        "wrong-version",
        "not-fullscreen",
        "changed-actor",
        "invented-nonmodal",
        "surviving-surface",
        "missing-receipt",
        "invalid-receipt",
        "receipt-argv",
        "missing-reset",
        "missing-fastboot",
        "false-fastboot",
    ],
)
def test_native_xemu_requires_honest_surface_actor_and_independent_completion(
    tmp_path: Path, fault: str
) -> None:
    """Consumer acceptance requires native proof without weakening stock exit."""
    clock, world, probe, receipt, configuration = native_xemu_fixture(fault)
    artifacts = Artifacts(tmp_path, "a4" * 16)
    try:
        coordinator = Coordinator(
            config=configuration,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id="a4" * 16,
        )
        coordinator.active_definition = get_case("xemu/stock")
        case = make_case(coordinator=coordinator, name="xbox-xemu")
        case.report = probe
        case.stock_game_stop_receipt = None if fault == "missing-receipt" else receipt
        if fault == "receipt-argv":
            receipt["emulator"] = dict(record(receipt["emulator"]), argv=["-version"])
        key = case.name + "-selection.json"
        artifacts.put(key, json.dumps({"entry": world.selection_entry}).encode())
        case.captures[key] = key
        for name in ("selected.log", "emulator-before-exit.png"):
            case.captures[case.name + "-" + name] = case.name + "-" + name
        if fault == "none":
            admit_report(
                case=case,
                settings=coordinator.config,
                directory=coordinator.artifacts.path,
            )
        else:
            with pytest.raises(NativeError):
                admit_report(
                    case=case,
                    settings=coordinator.config,
                    directory=coordinator.artifacts.path,
                )
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    ("changed_field", "replacement"),
    [
        (None, None),
        ("config", "/userdata/system/configs/xemu/operator-private.toml"),
        ("config_path", "/userdata/system/configs/xemu/operator-private.toml"),
        ("config", {"fixture": "unretained xemu TOML contents"}),
        ("config_path", 42),
    ],
)
def test_collected_xemu_config_paths_survive_private_reduction(
    tmp_path: Path, changed_field: str | None, replacement: object
) -> None:
    """Reopen required paths from private collection without leaking other values."""
    clock, world, probe, receipt, configuration = native_xemu_fixture()
    definition = get_case("xemu/stock")
    expected = "/userdata/system/configs/xemu/xemu.toml"
    fields = (
        ("disposable_state", "config"),
        ("native_device_consumption", "config_path"),
    )
    for section, field in fields:
        if changed_field == field:
            mutable_receipt(probe[section])[field] = replacement
    backend = mutable_receipt(probe["backend_identity"])
    backend["config"] = expected
    backend["config_contents"] = {"fixture": "unretained xemu TOML contents"}

    class XemuEvidenceWorld(World):
        @override
        def evidence(self, request: dict[str, object]) -> dict[str, object]:
            assert request["canonical_id"] == definition.id
            return {
                "files": {
                    "emulator-probe.json": base64.b64encode(
                        json.dumps(probe).encode()
                    ).decode(),
                    "selection.json": base64.b64encode(
                        json.dumps({"entry": world.selection_entry}).encode()
                    ).decode(),
                    "selected.log": base64.b64encode(b"Modeled xemu output").decode(),
                    "emulator-before-exit.png": base64.b64encode(
                        fixture_png(width=definition.width, height=definition.height)
                    ).decode(),
                },
                "stock_game_stop_receipt": receipt,
            }

    run_id = "a4" * 16
    with Artifacts(tmp_path, run_id) as artifacts:
        coordinator = Coordinator(
            config=configuration,
            transport=XemuEvidenceWorld(clock),
            clock=clock,
            artifacts=artifacts,
            run_id=run_id,
        )
        coordinator.active_definition = definition
        case = make_case(coordinator=coordinator, name=definition.legacy_name)
        assert not collect(coordinator=coordinator, case=case, deadline=10)
        retained_bytes = (artifacts.path / "xbox-xemu-emulator-probe.json").read_bytes()
        assert b"operator-private.toml" not in retained_bytes
        assert b"unretained xemu TOML contents" not in retained_bytes
        retained = record(json.loads(retained_bytes))
        backend = record(retained["backend_identity"])
        assert not {"config", "config_contents"} & backend.keys()
        for section, field in fields:
            observed = record(retained[section])
            if changed_field == field:
                assert field not in observed
            else:
                assert observed[field] == expected
        reopened = dataclasses.replace(case, report=retained)
        if changed_field is None:
            admit_report(
                case=reopened,
                settings=coordinator.config,
                directory=coordinator.artifacts.path,
            )
            assert reopened.behavior_passed
        else:
            message = (
                "Qualified stock HDD/disposable Xbox state missing"
                if changed_field == "config"
                else "xemu stock TOML/disc/SDL3 consumer evidence incomplete"
            )
            with pytest.raises(NativeError, match=message):
                admit_report(
                    case=reopened,
                    settings=coordinator.config,
                    directory=coordinator.artifacts.path,
                )


def test_native_xemu_machine_pass_cannot_qualify_bios_only_pixels(
    tmp_path: Path,
) -> None:
    """Native output/exit success remains unreviewed selected-guest evidence."""

    class ReportCoordinator(Coordinator):
        """Reduce the already supplied machine observations without a live run."""

        def completed_report(self, case: NativeCase) -> tuple[dict[str, object], bool]:
            """Assemble the completed report and report whether any case qualifies."""
            self.cases = [case]
            report = assemble_report(
                coordinator=self,
                names=[case.name],
                errors=[],
                selected_case=emulator_case(case.name),
            )
            return report, bool(case_qualifications(coordinator=self, report=report))

    clock, world, probe, receipt, configuration = native_xemu_fixture()
    artifacts = Artifacts(tmp_path, "a5" * 16)
    try:
        coordinator = ReportCoordinator(
            config=configuration,
            transport=world,
            clock=clock,
            artifacts=artifacts,
            run_id="a5" * 16,
        )
        coordinator.active_definition = get_case("xemu/stock")
        case = make_case(coordinator=coordinator, name="xbox-xemu")
        case.report = probe
        case.stock_game_stop_receipt = receipt
        case.cleanup = {
            "status": "passed",
            "lobby_absent": True,
            "container_absent": True,
            "state_removed": True,
        }
        report, eligible = coordinator.completed_report(case)
        assert report["status"] == "passed"
        assert report["acceptance_complete"] is False
        assert record(sequence(report["cases"])[0])["visual_acceptance"] == "unreviewed"
        assert not eligible
    finally:
        artifacts.close()
