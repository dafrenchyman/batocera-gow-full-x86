"""Parent input and backend barriers stop qualification after reached proof."""

import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.reports.saved import validate_saved_run
from batocera_gow.host.native.reports.saved_origins import read_bound_case_report
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot
from batocera_gow.host.qualification.local import LocalChecks
from batocera_gow.host.qualification.packaged import PackagedChecks
from batocera_gow.host.qualification.workflow import (
    Qualification,
    preservation_evidence,
)
from batocera_gow.runtime import integration_cases
from tests.integration.local.native.session.session_fixtures import (
    SessionWorld,
    native_receiver_config,
)
from tests.integration.local.native.validation.coordination_fixtures import (
    FixtureTransport,
)
from tests.integration.local.qualification.build_fixtures import (
    REVIEW_SELECTION,
    ReviewImages,
    ReviewTarget,
    selected44_checkout,
)
from tests.integration.local.qualification.native_fixtures import (
    REVIEW_PARENT,
    finite_case_inventory,
)
from tests.integration.local.qualification.packaged_fixtures import (
    ContainerBoundary,
    use_packaged_component_result,
)
from tests.integration.local.qualification.parent_fixtures import (
    ParentProcessTransport,
    parent_gate_checks,
)


@pytest.mark.parametrize(
    "fault",
    [
        "fail",
        "skip",
        "wrong-image",
        "wrong-build",
        "combined-missing",
        "combined-reflection",
    ],
)
def test_qualification_automatically_stops_on_actual_parent_input_failure(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    """No frontend or emulator starts after real bad parent-regression input."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = selected44_checkout(checkout)
    base_configuration = native_receiver_config()
    finite_case_inventory(monkeypatch, "parent-input/" + REVIEW_PARENT, "frontend/full")
    boundary = ContainerBoundary()
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    world.reservation_target = ReviewTarget(present=True)
    configuration = replace(
        base_configuration,
        build_id=snapshot.build_id,
        project_root=snapshot.root,
        selectors=("all",),
    )
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)
    check = parent_gate_checks(
        tmp_path / "parent-suite",
        image=snapshot.image,
        build_id=snapshot.build_id,
        fault=fault,
        required_cases=(REVIEW_PARENT,),
        manifest=integration_cases.manifest_record(REVIEW_SELECTION),
    )
    check.remote = ParentProcessTransport(
        tmp_path, fault, manifest=integration_cases.manifest_record(REVIEW_SELECTION)
    )
    check.native = configuration

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            session = NativeSession(
                snapshot=snapshot,
                config=configuration,
                transport=FixtureTransport(world),
                images=ReviewImages(snapshot.build_id),
                artifacts=owned,
            )
            session.parent_input = check
            with session:
                yield session
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, os.environ),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        assert result["status"] == "failed"
        assert result["full_qualification"] is False
        native_phase = record(record(result["phases"])["native"])
        session_path = artifacts.path / str(native_phase["evidence"])
        retained = record(json.loads(session_path.read_bytes()))
        parent_id = "parent-input/" + REVIEW_PARENT
        path, parent_case = read_bound_case_report(
            root=session_path.parent,
            binding=record(record(retained["report_evidence"])[parent_id]),
            case_id=parent_id,
            read_current=validate_saved_run,
        )
        parent = record(
            json.loads((path.parent / "parent-input-report.json").read_bytes())
        )
        assert record(sequence(parent_case["cases"])[0])["status"] == "failed"
        assert parent["status"] == "failed"
        assert parent["cleanup_complete"] is True
        assert parent["exit_code"] == (1 if fault == "fail" else 0)
        assert [
            (record(row)["case_id"], record(row)["status"])
            for row in sequence(retained["cases"])
        ] == [(parent_id, "failed"), ("frontend/full", "not-run")]
        assert retained["session_error"] == (
            "Required parent-input prerequisite did not pass"
        )
        assert retained["full_regression_gate"] is False
        assert world.allocations == []
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        assert native_phase["cleanup_complete"] is True
        assert retained["cleanup_complete"] is True
    finally:
        artifacts.close()


def test_native44_qualification_retains_combined_receivers_before_backend_refusal(
    checkout: tuple[BuildSnapshot, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Complete receiver proof cannot qualify unavailable required backend inputs."""
    use_packaged_component_result(monkeypatch)
    snapshot, manifest, stock = selected44_checkout(checkout)
    finite_case_inventory(
        monkeypatch, "frontend/full", "transport/lifecycle", "nes/fceumm"
    )
    boundary = ContainerBoundary()

    class BackendPreflightRefusal(SessionWorld):
        """Refuse the later backend preflight after two genuine case cleanups."""

        @override
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "preflight" and self.removals == [
                "frontend",
                "receivers",
            ]:
                self.requests.append(value)
                message = "Selected backend media mount is unavailable"
                raise NativeError(message)
            return super().request(value, timeout)

    world = BackendPreflightRefusal(native=True, build_id=snapshot.build_id)
    world.reservation_target = ReviewTarget(present=True)
    monkeypatch.setattr(native_session, "SystemClock", lambda: world.clock)
    artifacts = Artifacts(tmp_path / "results", uuid.uuid4().hex)

    @contextmanager
    def native() -> Iterator[NativeSession]:
        owned = Artifacts(artifacts.path / "native", uuid.uuid4().hex)
        try:
            session = NativeSession(
                snapshot=snapshot,
                config=replace(
                    native_receiver_config(),
                    build_id=snapshot.build_id,
                    project_root=snapshot.root,
                    selectors=("all",),
                ),
                transport=FixtureTransport(world),
                images=ReviewImages(snapshot.build_id),
                artifacts=owned,
            )
            with session:
                yield session
        finally:
            owned.close()

    try:
        result = Qualification(
            snapshot=snapshot,
            preservation=lambda: preservation_evidence(snapshot, manifest, stock),
            local=LocalChecks(snapshot.root, boundary, os.environ),
            packaged=PackagedChecks(snapshot.image, ["fixture-docker"], boundary, {}),
            native=native,
            artifacts=artifacts,
        ).run()
        phases = record(result["phases"])
        assert record(phases["local"])["status"] == "passed"
        assert record(phases["packaged"])["status"] == "passed"
        native_result = record(phases["native"])
        session_path = artifacts.path / str(native_result["evidence"])
        assert native_result["cleanup_complete"] is True
        assert native_result["failure"] == "invalid-native-aggregate"
        with pytest.raises(NativeError, match="incomplete or contradictory"):
            validate_saved_run(session_path)
        retained_session = record(json.loads(session_path.read_bytes()))
        bindings = record(retained_session["report_evidence"])
        _, receiver_report = read_bound_case_report(
            root=session_path.parent,
            binding=record(bindings["transport/lifecycle"]),
            case_id="transport/lifecycle",
            read_current=validate_saved_run,
        )
        receiver = record(sequence(receiver_report["cases"])[0])
        assert receiver["status"] == "passed"
        assert [
            record(row)["status"]
            for row in sequence(record(receiver["native_transport"])["checks"])
        ] == ["passed"] * 8
        assert [
            (record(row)["name"], record(row)["status"])
            for row in sequence(receiver_report["receiver_checks"])
        ] == [
            ("stock_combo_exit_held_and_pointer_reset", "passed"),
            ("stock_context_pointer_button", "passed"),
            ("context_switch_without_shortcut_leakage", "passed"),
            ("held_graceful_source_removal_and_recreation", "passed"),
            ("stock_command_once_per_stock_release", "passed"),
        ]
        assert world.allocations == world.removals == ["frontend", "receivers"]
        assert_backend_preflight_refusal(session_path, bindings)
        assert result["cleanup_complete"] is True
        assert native_result["full_regression_gate"] is False
        assert result["full_qualification"] is False
        assert result["status"] == "failed"
    finally:
        artifacts.close()


def assert_backend_preflight_refusal(
    session_path: Path, bindings: dict[str, object]
) -> None:
    """Keep the original refusal distinct from earlier passed cases and cleanup."""
    _, failed = read_bound_case_report(
        root=session_path.parent,
        binding=record(bindings["nes/fceumm"]),
        case_id="nes/fceumm",
        read_current=validate_saved_run,
    )
    failed_case = record(sequence(failed["cases"])[0])
    assert failed_case["status"] == "failed"
    refusal = record(failed_case["original_failure"])
    assert refusal["operation"] == "preflight"
    assert refusal["message"] == "Selected backend media mount is unavailable"
