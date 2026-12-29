"""Retained Xenia sessions, original failure precedence and exclusive boundaries."""

import base64
import copy
import dataclasses
import json
from pathlib import Path
from typing import override

import pytest

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.acquisition.collection import collect
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.reports.admission import admit_report
from batocera_gow.host.native.reports.projection import (
    sanitize,
    selected_probe_evidence,
)
from batocera_gow.runtime.emulators.media.catalog import emulator_case, load_catalog
from batocera_gow.runtime.integration_cases import get_case
from tests.integration.local.native.reports.xenia.publication_fixtures import (
    published_xenia_files,
)
from tests.integration.local.native.reports.xenia.session_fixtures import (
    V44,
    failed_selection_probe,
    xenia_probe,
)
from tests.integration.local.native.validation.coordination_fixtures import config
from tests.integration.local.native.validation.session_inputs import FakeClock
from tests.integration.local.native.validation.session_world import World
from tests.integration.local.native.validation.xenia_review_fixtures import CASE


def test_selected_probe_retains_session_proof_without_arbitrary_environment() -> None:
    """Private receipts survive replay, while unrelated generated variables do not."""
    probe, _ = xenia_probe()
    session = record(sequence(probe["xenia_sessions"])[0])
    consumption = record(session["native_device_consumption"])
    environment = record(consumption["environment"])
    environment["UNRELATED_PRIVATE_VALUE"] = "fixture-private-marker"
    consumption["environment"] = environment
    session["native_device_consumption"] = consumption
    probe["xenia_sessions"] = [session, sequence(probe["xenia_sessions"])[1]]
    retained = selected_probe_evidence(probe)
    restored = record(sequence(retained["xenia_sessions"])[0])
    assert "backend" not in restored
    assert restored["stock_completion"] == session["stock_completion"]
    assert "fixture-private-marker" not in json.dumps(retained)
    assert "/userdata/roms/xbox360/synthetic.iso" not in json.dumps(sanitize(retained))
    assert sanitize(retained) == sanitize(probe)


@pytest.mark.parametrize(
    "session_field",
    [{}, {"xenia_sessions": None}, {"xenia_sessions": {}}, {"xenia_sessions": "bad"}],
    ids=["missing", "null", "object", "text"],
)
def test_failed_xenia_preserves_unobserved_session_field(
    session_field: dict[str, object],
) -> None:
    """A producer failure cannot become a serializer failure or invented session."""
    probe = {**failed_selection_probe(), **session_field}
    original = copy.deepcopy(probe)
    retained = selected_probe_evidence(probe)
    assert retained["status"] == "failed"
    assert retained["errors"] == ["Native emulator observation failed", "MediaError"]
    assert ("xenia_sessions" in retained) == ("xenia_sessions" in session_field)
    assert retained.get("xenia_sessions") == session_field.get("xenia_sessions")
    assert "environment" not in retained
    assert "windows_observer" not in retained
    assert "guest_response" not in retained
    assert probe == original


@pytest.mark.parametrize(
    "session_field",
    [
        {},
        {"xenia_sessions": None},
        {"xenia_sessions": {}},
        {"xenia_sessions": "bad"},
        {"xenia_sessions": [None]},
    ],
    ids=["missing", "null", "object", "text", "malformed-row"],
)
def test_passed_xenia_still_rejects_missing_or_malformed_session_proof(
    session_field: dict[str, object],
) -> None:
    """Failed-producer retention never relaxes the successful proof boundary."""
    probe = {**failed_selection_probe(), **session_field, "status": "passed"}
    with pytest.raises(NativeError):
        selected_probe_evidence(probe)


@pytest.mark.parametrize("reached_exit", [False, True], ids=["early", "after-exit"])
def test_failed_xenia_collection_retains_original_producer_before_refusal(
    tmp_path: Path, *, reached_exit: bool
) -> None:
    """Retain the failed probe and require a callback only after normal exit."""
    probe = failed_selection_probe()
    probe["unsupported_environment"] = {"ENV_VALUE": "must-not-be-retained"}
    probe["opaque_configuration"] = {"private_setting": "must-not-be-retained"}
    if reached_exit:
        probe.update(
            errors=["Native emulator observation failed", "NativeError"],
            chord={"pressed": True, "released": True},
            termination_observation={
                "launcher": {"code": 0},
                "emulator": {"live": False},
            },
        )
    settings = dataclasses.replace(
        config(),
        image_selection=V44,
        build_id="f" * 32,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory={
            path: {"path": path} for path in emulator_case(CASE).inventory_paths(V44)
        },
    )
    staged = {
        "emulator-probe.json": json.dumps(probe).encode(),
        "selected.log": b"Native emulator observation failed\nMediaError\n",
    }

    class FailedProducer(World):
        """Model retained transport bytes only, without a native launch."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Deliver the original failure through the real collection consumer."""
            if value["action"] != "collect":
                return super().request(value, timeout)
            return {
                "files": {
                    name: base64.b64encode(data).decode()
                    for name, data in staged.items()
                    if name in sequence(value["files"])
                }
            }

    artifacts = Artifacts(tmp_path / "failed-collected", "5" * 32)
    clock = FakeClock()
    coordinator = Coordinator(
        config=settings,
        transport=FailedProducer(clock),
        clock=clock,
        artifacts=artifacts,
        run_id="5" * 32,
    )
    try:
        coordinator.active_definition = get_case("xenia/canary")
        case = make_case(coordinator=coordinator, name=CASE)
        if reached_exit:
            with pytest.raises(
                NativeError, match="Independent stock gameStop receipt unavailable"
            ):
                collect(coordinator=coordinator, case=case, deadline=2)
        else:
            collect(coordinator=coordinator, case=case, deadline=2)
        captured = json.loads(
            (artifacts.path / (CASE + "-emulator-probe.json")).read_bytes()
        )
        assert captured["status"] == "failed"
        assert captured["errors"] == probe["errors"]
        assert "xenia_sessions" not in captured
        assert "must-not-be-retained" not in json.dumps(captured)
        assert case.report == probe
        assert case.stock_game_stop_receipt is None
        with pytest.raises(NativeError, match="Native probe did not pass"):
            admit_report(
                case=case,
                settings=coordinator.config,
                directory=coordinator.artifacts.path,
            )
        assert not list(artifacts.path.glob("*-qualification.json"))
    finally:
        artifacts.close()


def test_xenia_collection_preserves_both_exclusive_boundary_publications(
    tmp_path: Path,
) -> None:
    """Cold-session observations cannot collide with or overwrite fresh evidence."""
    raw, stock = published_xenia_files(tmp_path)
    inventory = record(json.loads(stock.read_bytes())["entries"])
    settings = dataclasses.replace(
        config(),
        image_selection=V44,
        build_id="f" * 32,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=V44
        ),
        inventory=inventory,
    )
    staged = {
        "xenia-fresh-emulator-before-chord.json": b'{"phase":"fresh"}',
        "xenia-cold-emulator-before-chord.json": b'{"phase":"cold"}',
    }

    class Boundaries(World):
        """Return only requested independently staged fresh/cold boundary bytes."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Model the delivered collection boundary without native side effects."""
            if value["action"] != "collect":
                return super().request(value, timeout)
            return {
                "files": {
                    name: base64.b64encode(data).decode()
                    for name, data in staged.items()
                    if name in sequence(value["files"])
                }
            }

    artifacts = Artifacts(tmp_path / "collected", "4" * 32)
    clock = FakeClock()
    coordinator = Coordinator(
        config=settings,
        transport=Boundaries(clock),
        clock=clock,
        artifacts=artifacts,
        run_id="4" * 32,
    )
    try:
        coordinator.active_definition = get_case("xenia/canary")
        case = make_case(coordinator=coordinator, name=CASE)
        collect(coordinator=coordinator, case=case, deadline=2)
        for name, data in staged.items():
            path = artifacts.path / (CASE + "-" + name)
            assert json.loads(path.read_bytes()) == json.loads(data)
        assert raw.exists()
    finally:
        artifacts.close()
