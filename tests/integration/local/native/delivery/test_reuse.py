"""Distinguish exact resident reuse from admitted cold image delivery."""

import copy
import json
from dataclasses import replace

import pytest

from batocera_gow.common.images import image_identity
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.case_setup import make_case
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from tests.integration.local.native.delivery.preparation_fixtures import Images, Target
from tests.integration.local.native.delivery.target_fixtures import DeviceFreeTarget


def test_native_session_keeps_selected_image_after_source_and_stage_edits(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """Preparation uses the selected image even when local files change later."""
    snapshot, config, images, artifacts = session_inputs
    assert isinstance(images, Images)
    (snapshot.root / "uv.lock").write_text("changed after build", encoding="utf-8")
    (snapshot.runtime / "changed.py").write_text("changed stage", encoding="utf-8")
    target = Target(present=True)
    try:
        with NativeSession(snapshot, config, target, images, artifacts) as session:
            assert session.preparation["status"] == "passed"
            assert session.preparation["image"] == snapshot.image
            assert session.preparation["reused"] is True
            assert images.saves == 0
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["schema"] == 3
        assert aggregate["image"] == snapshot.image
        assert aggregate["build_id"] == snapshot.build_id
        assert "drift" not in aggregate
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize("present", [False, True])
def test_preparation_reuses_or_transfers_once_and_preserves_foreign_state(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    *,
    present: bool,
) -> None:
    """Repeat preparation does not upload again and completion removes owned state."""
    snapshot, config, images, artifacts = session_inputs
    target = Target(present=present)
    try:
        with NativeSession(snapshot, config, target, images, artifacts) as session:
            session.prepare()
            assert session.preparation["reused"] is present
            assert target.loads == (0 if present else 1)
            assert "native-session-reservation" in target.states
        assert target.states == {"foreign-state": "foreign-owner"}
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["cases"] == []
        assert aggregate["acceptance_complete"] is False
        assert aggregate["cleanup_complete"] is True
    finally:
        artifacts.close()


@pytest.mark.parametrize("resident", [False, True])
def test_device_free_preparation_and_finalization_never_require_session_services(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    *,
    resident: bool,
) -> None:
    """Image-only reuse and delivery need neither case metadata nor services."""
    snapshot, config, images, artifacts = session_inputs
    assert isinstance(images, Images)
    images.integration_label = None
    target = DeviceFreeTarget(present=resident, images=images)
    image_config = replace(
        config,
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        selectors=(),
        session_required=False,
    )
    session = NativeSession(
        snapshot=snapshot,
        config=image_config,
        transport=target,
        images=images,
        artifacts=artifacts,
    )
    try:
        session.prepare(session_required=False)
        with pytest.raises(NativeError, match="cannot authorize"):
            session.prepare(session_required=True)
        assert session.reservation is not None
        coordinator, _ = session.reservation
        with pytest.raises(NativeError, match="Image-only"):
            make_case(coordinator=coordinator, name="frontend")
        with pytest.raises(NativeError, match="cannot authorize"):
            coordinator.run()
        assert session.preparation["reused"] is resident
        session.finish()
        assert target.loads == (0 if resident else 1)
        assert target.states == {"foreign-state": "foreign-owner"}
        assert target.actions.index("image_capacity") < target.actions.index(
            "image_allocate"
        )
    finally:
        artifacts.close()


def test_image_identity_keeps_layer_order_and_full_configuration() -> None:
    """Matching IDs or labels alone cannot hide changed layers or image settings."""
    image = Images().inspect("sha256:" + "a" * 64)
    changed = copy.deepcopy(image)
    changed["RootFS"] = {
        "Type": "layers",
        "Layers": ["sha256:" + "d" * 64, "sha256:" + "b" * 64],
    }
    assert image_identity(image) != image_identity(changed)
    changed = copy.deepcopy(image)
    changed["Config"] = {**record(changed["Config"]), "WorkingDir": "/unexpected"}
    assert image_identity(image) != image_identity(changed)


@pytest.mark.parametrize("resident", [False, True])
def test_missing_producer_metadata_refuses_only_absent_image(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    *,
    resident: bool,
) -> None:
    """Legacy image reuse remains valid but cannot authorize a fresh stream."""
    snapshot, config, images, artifacts = session_inputs
    producer = snapshot.runtime.parent / "build-manifest.json"
    producer.unlink()
    target = DeviceFreeTarget(present=resident)
    session = NativeSession(
        snapshot=snapshot,
        config=replace(config, session_required=False),
        transport=target,
        images=images,
        artifacts=artifacts,
    )
    try:
        if resident:
            session.prepare(session_required=False)
            assert session.preparation["reused"] is True
        else:
            with pytest.raises(FileNotFoundError):
                session.prepare(session_required=False)
            assert "image_capacity" not in target.actions
            assert target.loads == 0
    finally:
        session.finish()
        artifacts.close()


def test_known_producer_exceeds_selected_envelope_before_stream_or_load(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """A valid tiny envelope is not permission to discover known overflow by saving."""
    snapshot, config, images, artifacts = session_inputs
    target = DeviceFreeTarget(present=False)
    session = NativeSession(
        snapshot=snapshot,
        config=replace(config, session_required=False, image_byte_limit=1),
        transport=target,
        images=images,
        artifacts=artifacts,
    )
    try:
        with pytest.raises(NativeError, match=r"producer.*envelope"):
            session.prepare(session_required=False)
        assert "image_capacity" not in target.actions
        assert target.loads == 0
    finally:
        session.finish()
        artifacts.close()
