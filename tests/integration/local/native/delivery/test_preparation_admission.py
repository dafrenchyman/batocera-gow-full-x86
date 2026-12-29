"""Preserve selected-image compatibility, configuration and explicit authority."""

from dataclasses import replace
from pathlib import Path
from typing import cast, override

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.coordination import Coordinator
from batocera_gow.host.native.preparation.opening import require_authorization
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.runtime.emulators.media.catalog import emulator_case, load_catalog
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.native.delivery.preparation_fixtures import Images, Target
from tests.integration.local.native.delivery.target_fixtures import DeviceFreeTarget
from tests.integration.local.native.validation.session_inputs import FakeClock

_GIB = 1024**3


@pytest.mark.parametrize(
    ("label", "reason"),
    [
        (None, "missing or malformed"),
        ("[]", "missing or malformed"),
        ('{"version":true,"cases":{}}', "manifest version"),
        ('{"version":2,"cases":{"frontend/full":2}}', "manifest version"),
        ('{"version":1,"cases":{"frontend/full":3}}', "transport/lifecycle"),
        (
            '{"version":1,"cases":{"frontend/full":3,"transport/lifecycle":true}}',
            "transport/lifecycle",
        ),
        (
            '{"version":1,"cases":{"frontend/full":3,"transport/lifecycle":3}}',
            "transport/lifecycle",
        ),
        (
            '{"version":1,"cases":{"frontend/full":1,"frontend/full":2}}',
            "missing or malformed",
        ),
    ],
)
@pytest.mark.parametrize("local", [False, True], ids=["ssh", "local"])
def test_incompatible_image_refuses_before_native_allocation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    label: str | None,
    reason: str,
    *,
    local: bool,
) -> None:
    """Inspect the exact image before the local namespace or remote reservation."""
    snapshot, config, images, artifacts = session_inputs
    assert isinstance(images, Images)
    images.integration_label = label
    target = Target(present=True)
    config = replace(config, selectors=("frontend/full", "transport/lifecycle"))
    if local:
        target.target_kind = "local"
        target.target = "local"
        config = replace(
            config,
            target_kind="local",
            target="local",
            target_identity={"machine_id": "e" * 32},
            host_root="/tmp/gow-native-" + artifacts.path.name,  # noqa: S108
        )
        target.target_identity = config.target_identity
    try:
        session = NativeSession(
            snapshot=snapshot,
            config=config,
            transport=target,
            images=images,
            artifacts=artifacts,
        )
        with pytest.raises(NativeError, match=reason), session:
            pytest.fail("Incompatible image reached the admitted session")
        assert not target.actions
        assert target.states == {"foreign-state": "foreign-owner"}
        assert images.saves == 0
        assert session.finish()["cleanup_complete"] is True
    finally:
        artifacts.close()


@pytest.mark.parametrize("fault", ["image-id", "missing-cases"])
def test_device_free_case_requires_metadata_for_the_exact_local_image(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    fault: str,
) -> None:
    """Device-free runtime selection requires its revision on the exact image."""
    snapshot, config, _, artifacts = session_inputs
    config = replace(
        config,
        selectors=("system/userdata-lifecycle",),
        session_required=False,
    )

    class WrongImages(Images):
        @override
        def inspect(self, image: str) -> dict[str, object]:
            inspected = super().inspect(image)
            if fault == "image-id":
                inspected["Id"] = "sha256:" + "d" * 64
            return inspected

    target = Target(present=True)
    images = WrongImages()
    if fault == "missing-cases":
        images.integration_label = '{"version":1,"cases":{}}'
    match = (
        "differs from selected immutable image"
        if fault == "image-id"
        else "system/userdata-lifecycle"
    )
    try:
        with (
            pytest.raises(NativeError, match=match),
            NativeSession(
                snapshot=snapshot,
                config=config,
                transport=target,
                images=images,
                artifacts=artifacts,
            ),
        ):
            pytest.fail("Unadmitted device-free execution must not yield")
        assert not target.actions
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


def test_preparation_admits_selected_applicable_scope_only(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """Unselected revisions and a v44-only leaf cannot block 43.1 preparation."""
    snapshot, config, images, artifacts = session_inputs
    assert isinstance(images, Images)
    images.integration_label = (
        '{"version":1,"cases":{"frontend/full":3,"transport/lifecycle":3}}'
    )
    config = replace(config, selectors=("frontend/full", "frontend/display"))
    target = Target(present=True, images=images)
    try:
        with NativeSession(
            snapshot=snapshot,
            config=config,
            transport=target,
            images=images,
            artifacts=artifacts,
        ) as session:
            assert session.preparation["reused"] is True
            before = dict(target.states)
            with pytest.raises(NativeError, match="not selected for preparation"):
                session.run("transport")
            assert target.states == before
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


def test_passing_local_revisions_do_not_waive_complete_remote_config(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """The target's matching case revisions cannot hide a different full config."""
    snapshot, config, images, artifacts = session_inputs
    target = Target(present=True, images=Images("e" * 32))
    try:
        with (
            pytest.raises(NativeError, match="Remote image identity mismatch"),
            NativeSession(
                snapshot=snapshot,
                config=config,
                transport=target,
                images=images,
                artifacts=artifacts,
            ),
        ):
            pytest.fail("A different full image configuration must not yield")
        assert target.states == {"foreign-state": "foreign-owner"}
        assert target.loads == 0
    finally:
        artifacts.close()


def test_shipped_only_preparation_preserves_profile_without_external_media(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """Preparing an exact shipped image needs no synthetic library directories."""
    snapshot, config, images, artifacts = session_inputs
    selection = ImageSelection("44", "v3", "stock-labwc")
    declaration = emulator_case("mrboom-mrboom")
    settings = replace(
        config,
        roots=None,
        selectors=("mrboom/wayland",),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        inventory={
            path: {
                "type": 32768,
                "mode": 0o644,
                "uid": 0,
                "gid": 0,
                "mtime_ns": 0,
                "xattrs": {},
                "size": 1,
            }
            for path in declaration.inventory_paths(selection)
        },
    )
    target = Target(present=True)
    try:
        with NativeSession(snapshot, settings, target, images, artifacts) as session:
            assert session.preparation["reused"] is True
            assert target.preflight_protected == [
                [str(Path(settings.host_root) / "profile-data")]
            ]
            assert target.loads == 0
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    ("workers", "environment"),
    [("2", {}), ("auto", {}), (None, {"PYTEST_XDIST_WORKER": "gw0"})],
)
def test_native_authorization_refuses_unsafe_workers(
    workers: str | None,
    environment: dict[str, str],
) -> None:
    """Session scope never substitutes for actual serial execution."""
    with pytest.raises(NativeError, match="parallel"):
        require_authorization(
            enabled=True,
            target="fixture",
            authorized_target="fixture",
            host_root="/owned",
            authorized_root="/owned",
            workers=workers,
            worker_environment=environment,
        )


@pytest.mark.parametrize(
    ("enabled", "target", "root"),
    [
        (False, "fixture", "/owned"),
        (True, "other", "/owned"),
        (True, "fixture", "/foreign"),
    ],
)
def test_settings_cannot_grant_native_resource_authorization(
    *,
    enabled: bool,
    target: str,
    root: str,
) -> None:
    """Known connection/settings data still needs independent explicit permission."""
    with pytest.raises(NativeError, match="authorization"):
        require_authorization(
            enabled=enabled,
            target="fixture",
            authorized_target=target,
            host_root="/owned",
            authorized_root=root,
            workers=None,
            worker_environment={},
        )


@pytest.mark.parametrize("limit", [True, 0, -1, 32 * _GIB + 1, "1024"])
def test_native_configuration_refuses_invalid_image_envelope(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    limit: object,
) -> None:
    """The SDK cannot coerce malformed bounds or grow the shared ceiling."""
    _, config, _, artifacts = session_inputs
    try:
        with pytest.raises(NativeError, match="image byte envelope"):
            # Deliberately cross the typed SDK boundary with malformed runtime data.
            replace(config, image_byte_limit=cast("int", limit))
    finally:
        artifacts.close()


def test_native_control_retains_nondefault_image_envelope_and_inode_floor(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
) -> None:
    """A frozen SDK configuration and every framed request retain the same grant."""
    _, config, _, artifacts = session_inputs
    config = replace(config, image_byte_limit=18 * _GIB)
    coordinator = Coordinator(
        config=config,
        transport=DeviceFreeTarget(),
        clock=FakeClock(),
        artifacts=artifacts,
        run_id="a" * 32,
    )
    try:
        assert config.context_record()["image_byte_limit"] == 18 * _GIB
        request = coordinator.base("image_capacity")
        assert request["image_byte_limit"] == 18 * _GIB
        assert request["image_entry_limit"] == 262144
    finally:
        artifacts.close()
