"""Retain original preparation failures and unresolved owned reservations."""

import json
from dataclasses import replace

import pytest

import batocera_gow.host.native.preparation.development as preparation_development
import batocera_gow.host.native.preparation.resources as native_preparation_resources
import batocera_gow.host.native.session as native_session
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.delivery import preparation as image_preparation
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from tests.integration.local.native.delivery.preparation_fixtures import Target
from tests.integration.local.native.delivery.target_fixtures import DeviceFreeTarget
from tests.integration.local.native.validation.session_inputs import FakeClock


@pytest.mark.parametrize("failure", ["pipeline", "identity", "busy"])
def test_setup_failure_cleans_owned_allocations_before_fixture_yield(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    failure: str,
) -> None:
    """Failed transfer, loaded identity and contention cannot leak owned state."""
    snapshot, config, images, artifacts = session_inputs
    target = Target(failure=failure)
    try:
        with (
            pytest.raises((NativeError, InterruptedError)),
            NativeSession(snapshot, config, target, images, artifacts),
        ):
            pytest.fail("Nonpassing preparation must not yield")
        assert target.states == {"foreign-state": "foreign-owner"}
        if failure == "busy":
            assert "allocate" not in target.actions
    finally:
        artifacts.close()


def test_unresolved_cleanup_blocks_later_cases_and_retains_ownership_evidence(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """An unresolved owned archive is not converted to a passing session."""
    snapshot, config, images, artifacts = session_inputs
    target = Target(failure="cleanup")
    session = NativeSession(snapshot, config, target, images, artifacts)
    try:
        with pytest.raises(NativeError, match="cleanup"), session:
            pytest.fail("Unresolved transfer cleanup must fail setup")
        with pytest.raises(NativeError):
            session.run("frontend/full")
        assert target.states["foreign-state"] == "foreign-owner"
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["status"] == "failed"
        assert aggregate["cleanup_complete"] is False
    finally:
        artifacts.close()


@pytest.mark.parametrize("failure", ["lost-allocation", "lost-transfer-allocation"])
def test_lost_allocation_response_retains_recovery_and_blocks_success(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    failure: str,
) -> None:
    """Response loss cannot erase successful remote writes from cleanup accounting."""
    snapshot, config, images, artifacts = session_inputs
    target = Target(failure=failure)
    session = NativeSession(snapshot, config, target, images, artifacts)
    try:
        with pytest.raises(NativeError, match="Allocation response lost"), session:
            pytest.fail("Uncertain allocation must not yield")
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is False
        assert aggregate["status"] == "failed"
        assert aggregate.get("reservation") is None
        owner = record(
            json.loads(
                (artifacts.path / "image-reservation-owner-private.json").read_bytes()
            )
        )
        assert owner["action"] == "image_allocate"
        assert owner["case_id"] == "native-session-reservation"
        assert owner["host_root"] == config.host_root
        assert owner["image"] == snapshot.image
        assert owner["pin"] is None
        assert target.states["native-session-reservation"] == owner["token"]
        assert "native-session-reservation" in target.states
        assert target.states["foreign-state"] == "foreign-owner"
        assert "image_remove_state" not in target.actions
        if failure == "lost-transfer-allocation":
            transfer = record(record(aggregate["preparation"])["transfer"])
            assert transfer["case_id"] in target.states
            assert transfer["pin"] is None
            assert transfer["cleanup_complete"] is False
        with pytest.raises(NativeError):
            session.run("frontend/full")
    finally:
        artifacts.close()


@pytest.mark.parametrize("missing", ["render_node", "wolf_container"])
def test_parent_input_refuses_missing_session_settings_before_remote_effects(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    missing: str,
) -> None:
    """Parent-input cannot turn an image-only optional field into a device value."""
    snapshot, config, images, artifacts = session_inputs
    image_config = replace(
        config,
        render_node=None if missing == "render_node" else config.render_node,
        wolf_container=None if missing == "wolf_container" else config.wolf_container,
        session_required=False,
    )
    session = NativeSession(
        snapshot=snapshot,
        config=image_config,
        transport=DeviceFreeTarget(present=True),
        images=images,
        artifacts=artifacts,
    )

    class RefuseEffects:
        """Reject remote effects before any subprocess or owned allocation."""

        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            """Fail if admission sends any malformed request to the remote owner."""
            assert value
            assert timeout > 0
            pytest.fail("Missing session settings reached remote execution")

    checks = replace(session.parent_input, remote=RefuseEffects())
    try:
        result = checks.run(artifacts)
        assert result["status"] == "failed"
        failure = record(result["failure"])
        assert failure["operation"] == "parent-input"
        assert failure["class"] == "NativeError"
        assert failure["message"] == (
            "Parent-input execution requires real render and Wolf settings"
        )
        assert failure["errno"] is None
        assert result["evidence_complete"] is result["cleanup_complete"] is False
    finally:
        artifacts.close()


def test_primary_pipeline_error_survives_failed_owned_cleanup(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """Cleanup cannot replace the original delivery error or award usable state."""
    snapshot, config, images, artifacts = session_inputs
    target = Target(failure="pipeline-cleanup")
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=target,
        images=images,
        artifacts=artifacts,
    )
    try:
        with pytest.raises(NativeError, match="Transfer interrupted"), session:
            pytest.fail("Delivery failure must not yield")
        public_preparation = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )["preparation"]
        preparation = record(
            json.loads((artifacts.path / "image-preparation-private.json").read_bytes())
        )
        assert "message" not in record(record(public_preparation)["original_failure"])
        assert (
            record(record(preparation)["original_failure"])["message"]
            == "Transfer interrupted after allocation"
        )
        transfer = record(record(preparation)["transfer"])
        assert (
            record(transfer["cleanup_failure"])["message"] == "Owned cleanup unresolved"
        )
        assert transfer["cleanup_complete"] is False
        assert session.retain_reservation is True
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    ("delay", "lost"), [(899.0, False), (900.0, False), (901.0, True)]
)
def test_absolute_transfer_deadline_does_not_accept_late_success_or_replace_loss(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    delay: float,
    *,
    lost: bool,
) -> None:
    """A returned identity is not admission after the transfer's original deadline."""

    class Clock(FakeClock):
        def monotonic(self) -> float:
            return self.now()

    clock = Clock()
    original = NativeError("Load response lost after consumption")

    class TimedTarget(DeviceFreeTarget):
        def stream_image(
            self, images: LocalImages, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            assert 0 < timeout <= 900
            result = super().stream_image(images, value, timeout)
            clock.sleep(delay)
            if lost:
                raise original
            return result

    monkeypatch.setattr(native_session, "time", clock)
    monkeypatch.setattr(preparation_development, "time", clock)
    monkeypatch.setattr(native_preparation_resources, "time", clock)
    monkeypatch.setattr(image_preparation, "time", clock)
    monkeypatch.setattr(native_session, "SystemClock", lambda: clock)
    snapshot, config, images, artifacts = session_inputs
    image_config = replace(
        config,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        session_required=False,
    )
    target = TimedTarget()
    session = NativeSession(
        snapshot=snapshot,
        config=image_config,
        transport=target,
        images=images,
        artifacts=artifacts,
    )
    try:
        if delay < 900:
            with session:
                assert session.prepared is True
        else:
            with pytest.raises(NativeError) as caught, session:
                pytest.fail("Late success or transport loss cannot yield preparation")
            if lost:
                assert caught.value is original
            else:
                assert "deadline expired" in str(caught.value)
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()
