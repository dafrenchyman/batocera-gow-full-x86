"""Exercise preparation ownership and integrity through the transport boundary."""

import base64
import errno
import gzip
import hashlib
import io
import json
import os
import random
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from batocera_gow.host import integration_retention, native_preparation, native_remote
from batocera_gow.host.integration_recovery import reconcile_run
from batocera_gow.host.integration_report import (
    compose_saved_runs,
    read_bound_case_report,
    validate_saved_run,
)
from batocera_gow.host.integration_results import RunContext
from batocera_gow.host.integration_retention import DEFAULT_EXPIRY_SECONDS
from batocera_gow.host.integration_review_session import review_saved_case
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages, LocalImages
from batocera_gow.host.native_integration import NativeConfig, read_reproduction_record
from batocera_gow.host.native_preparation import NativeSession, require_authorization
from batocera_gow.host.native_remote import NativeError, record, sequence, text
from batocera_gow.host.native_replay import load_replay
from batocera_gow.provenance import INPUT_FILES
from batocera_gow.runtime.integration_cases import (
    INTEGRATION_MANIFEST_LABEL,
    RECEIVER_CASES,
    get_case,
    manifest_versions_label,
    resolve_selectors,
)
from batocera_gow.runtime.media_catalog import (
    emulator_case,
    load_catalog,
)
from batocera_gow.runtime.mounted_media import (
    ContentRoots,
    inspect_media,
    select_media,
    write_selection,
)
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection, profile_selection
from tests.integration.local.build_executable_fixtures import (
    FIXTURES,
    install_executable,
)
from tests.integration.local.test_native_integration import (
    FixtureTransport,
    MatrixWorld,
    NativeReceiversWithoutDiagnosticsWorld,
    NativeTransportWorld,
    execute,
    matrix_config,
)
from tests.integration.local.test_native_integration import (
    config as native_config,
)
from tests.integration.local.test_native_retention_failures import (
    RetentionTransport,
    cleanup_request,
)
from tests.integration.local.test_output_references import scanner, synthetic_proc

from .audio_fixtures import audio_health


class Images:
    """Supply a local immutable image and synthetic save archive without Docker."""

    def __init__(self, build_id: str = "f" * 32) -> None:
        """Observe only explicit saves through the local process boundary."""
        self.saves: int = 0
        self.build_id: str = build_id
        # Shared modeled daemon also serves fixtures exercising v44-only cases.
        self.integration_label: str | None = manifest_versions_label(
            profile_selection("batocera-v44-v3")
        )

    def inspect(self, image: str) -> dict[str, object]:
        """Observe only the requested immutable image."""
        return {
            "Id": image,
            "RootFS": {
                "Type": "layers",
                "Layers": ["sha256:" + "b" * 64, "sha256:" + "d" * 64],
            },
            "Architecture": "amd64",
            "Os": "linux",
            "Config": {
                "Labels": {
                    "org.opencontainers.image.revision": "worktree",
                    "org.opencontainers.image.version": "43.1",
                    "io.gow.full-x86.cpu-variant": "generic",
                    "io.gow.full-x86.display-backend": "xwayland-openbox",
                    "io.gow.full-x86.experimental": "true",
                    "io.gow.full-x86.input.sha256": "c" * 64,
                    "io.gow.full-x86.source.kind": "worktree",
                    "io.gow.full-x86.build-id": self.build_id,
                    **(
                        {INTEGRATION_MANIFEST_LABEL: self.integration_label}
                        if self.integration_label is not None
                        else {}
                    ),
                }
            },
        }

    def save(self, image: str, destination: Path, timeout: float) -> None:
        """Write harmless archive bytes through the local process boundary."""
        assert image == "sha256:" + "a" * 64
        assert 0 < timeout <= 300
        self.saves += 1
        destination.write_bytes(
            gzip.compress(b"synthetic docker-save archive", compresslevel=1, mtime=0)
        )


class Target:
    """Model exact images and independently owned state at the transport seam."""

    target_kind = "ssh"
    target = "test-target"
    target_identity: Mapping[str, str] | None = None

    def __init__(
        self,
        *,
        present: bool = False,
        failure: str = "",
        images: LocalImages | None = None,
    ) -> None:
        """Retain independent foreign state and injected boundary failures."""
        self.present: bool = present
        self.images: LocalImages = Images() if images is None else images
        self.failure: str = failure
        self.states: dict[str, str] = {"foreign-state": "foreign-owner"}
        self.actions: list[str] = []
        self.loads: int = 0
        self.preflight_protected: list[object] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Expose state and integrity results independently of host sequencing."""
        assert timeout > 0
        action = text(value["action"])
        self.actions.append(action)
        if action in ("preflight", "image_preflight"):
            self.preflight_protected.append(value["protected"])
            return {"wolf_id": "f" * 64, "root_pin": [1, 2, 3, 4, 5]}
        if action == "image_capacity":
            return {
                "observations": {"fixture": "external-capacity"},
                "admission": {"phases": value["storage_phases"]},
            }
        if action == "snapshot":
            return {
                "health": {
                    "wolf_id": "f" * 64,
                    "wolf_started": "fixture-start",
                    "wolf_running": self.failure != "busy",
                    "pulse_socket": True,
                    "pulse_audio": audio_health(),
                },
                "session_count": 1 if self.failure == "busy" else 0,
                "lobbies": [],
                "containers": [],
            }
        if action == "image_status":
            return {
                "present": self.present,
                "image": value["image"],
                "identity": native_remote.image_identity(
                    self.images.inspect(text(value["image"]))
                ),
            }
        return self._owned_request(value, action)

    def _owned_request(
        self, value: dict[str, object], action: str
    ) -> dict[str, object]:
        """Model only owner-validated transfer and disposable-state operations."""
        name = text(value["case_id"])
        owner = text(value["token"])
        if action == "image_allocate":
            if name in self.states:
                msg = "Owned allocation already exists"
                raise NativeError(msg)
            self.states[name] = owner
            if self.failure == "lost-allocation" or (
                self.failure == "lost-transfer-allocation"
                and name != "native-session-reservation"
            ):
                msg = "Allocation response lost after remote creation"
                raise NativeError(msg)
            return {"pin": {"owner": owner}}
        if self.states.get(name) != owner:
            msg = "Foreign state must survive"
            raise NativeError(msg)
        if action == "image_remove_state" and value.get("receipt_only") is True:
            return {"entered": False}
        if action == "image_remove_state":
            if (
                self.failure in ("cleanup", "pipeline-cleanup")
                and name != "native-session-reservation"
            ):
                msg = "Owned cleanup unresolved"
                raise NativeError(msg)
            del self.states[name]
            return {"removed": True}
        msg = "Unexpected preparation effect"
        raise AssertionError(msg)

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Model the expensive stream only for session ownership decisions."""
        assert timeout > 0
        assert images.inspect(text(value["image"]))["Id"] == value["image"]
        self.actions.append("image_stream")
        if self.failure in ("pipeline", "pipeline-cleanup"):
            message = "Transfer interrupted after allocation"
            raise NativeError(message)
        self.loads += 1
        self.present = True
        return {
            "image": "sha256:" + "e" * 64
            if self.failure == "identity"
            else value["image"],
            "identity": native_remote.image_identity(
                self.images.inspect(text(value["image"]))
            ),
        }


@pytest.fixture
def session_inputs(
    tmp_path: Path,
) -> tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts]:
    """Create matching real local provenance and explicit borrowed dependencies."""
    root = tmp_path / "checkout"
    for relative in (
        "src/batocera_gow/runtime",
        "build-assets/runtime",
        "tests/assets/input",
    ):
        (root / relative).mkdir(parents=True)
    for name in INPUT_FILES:
        (root / name).write_text("synthetic", encoding="utf-8")
    stage = root / "output/runtime"
    stage.mkdir(parents=True)
    image = "sha256:" + "a" * 64
    images = Images()
    manifest = root / "output/build.json"
    manifest.write_text(
        json.dumps(
            {
                "schema": 2,
                "build_id": "f" * 32,
                "source_kind": "worktree",
                "status": "success",
                "inventory_verified": True,
                "release": "43.1",
                "cpu_variant": "generic",
                "display_backend": "xwayland-openbox",
                "local_image": (
                    "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
                    + "f" * 32
                ),
                "image_id": image,
                "adapter_revision": "worktree",
                "input_sha256": "c" * 64,
            }
        ),
        encoding="utf-8",
    )
    producer = json.loads(manifest.read_text(encoding="utf-8"))
    producer["base"] = {
        "layers": ["sha256:" + "b" * 64],
        "physical_layers": [{"bytes": 10240}],
    }
    producer["preservation"] = {
        "result": {
            "layers": ["sha256:" + "b" * 64, "sha256:" + "d" * 64],
            "archive_metadata": {
                "schema": 1,
                "path_grammar": "canonical-posix-4096-128-v1",
                "image": image,
                "build_id": "f" * 32,
                "diff_ids": ["sha256:" + "d" * 64],
                "layers": [
                    {
                        "retained_name_bytes": 1,
                        "retained_positions": 1,
                        "charged_objects": 1,
                        "max_path_bytes": 1,
                        "max_path_parts": 1,
                        "archive_bytes": 10240,
                    }
                ],
            },
        }
    }
    (stage.parent / "build-manifest.json").write_text(
        json.dumps(producer), encoding="utf-8"
    )
    (stage.parent / "stock-manifest.json").write_text(
        json.dumps({"entries": {"/": {"type": 16384}}}), encoding="utf-8"
    )
    snapshot = BuildSnapshot.verify(root, manifest, stage, images)
    config = NativeConfig(
        image,
        "worktree",
        "c" * 64,
        ContentRoots("/srv/roms", "/srv/bios"),
        {
            "/opt/gow-full-x86/example.py": {
                "type": 32768,
                "mode": 0o644,
                "uid": 0,
                "gid": 0,
                "mtime_ns": 0,
                "xattrs": {},
                "size": 1,
            }
        },
        "/dev/dri/renderD128",
        "caps",
        project_root=Path.cwd(),
        catalog=load_catalog(),
        target_kind="ssh",
        target="test-target",
        target_identity=None,
        image_selection=ImageSelection("43.1", "generic", "xwayland-openbox"),
        build_id="f" * 32,
    )
    artifacts = Artifacts(tmp_path / "evidence", "a" * 32)
    return snapshot, config, images, artifacts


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


@pytest.mark.parametrize(
    ("label", "reason"),
    [
        (None, "missing or malformed"),
        ("[]", "missing or malformed"),
        ('{"version":true,"cases":{}}', "manifest version"),
        ('{"version":2,"cases":{"frontend/full":2}}', "manifest version"),
        ('{"version":1,"cases":{"frontend/full":2}}', "transport/lifecycle"),
        (
            '{"version":1,"cases":{"frontend/full":2,"transport/lifecycle":true}}',
            "transport/lifecycle",
        ),
        (
            '{"version":1,"cases":{"frontend/full":2,"transport/lifecycle":3}}',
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
        '{"version":1,"cases":{"frontend/full":2,"transport/lifecycle":3}}'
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


@pytest.fixture
def docker_save_child(tmp_path: Path) -> list[str]:
    """Run an executable image producer with binary output and private failures."""
    child = tmp_path / "selected docker.py"
    shutil.copyfile(FIXTURES / "docker_save_producer.py", child)
    return [sys.executable, str(child)]


def test_save_stream_is_readable_private_owned_and_exclusive(
    tmp_path: Path, docker_save_child: list[str]
) -> None:
    """Selected argv produces exact bytes without delegating path ownership."""
    command = [*docker_save_child, "success"]
    images = DockerImages(command)
    command[:] = ["must-not-use-mutated-command"]
    with tempfile.TemporaryDirectory(dir=tmp_path) as temporary:
        directory = Path(temporary)
        archive = directory / "image.tar"
        images.save("sha256:fixture", archive, 5)
        encoded = archive.read_bytes()
        assert gzip.decompress(encoded) == b"archive\x00\xff\n"
        assert encoded[:8] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00"
        assert archive.stat().st_uid == os.geteuid()
        assert archive.stat().st_mode & 0o777 == 0o600
        assert directory.stat().st_mode & 0o777 == 0o700
        with pytest.raises(NativeError) as failure:
            images.save("sha256:fixture", archive, 5)
        assert isinstance(failure.value.__cause__, FileExistsError)
        assert archive.read_bytes() == encoded
    assert not directory.exists()


@pytest.mark.parametrize(
    "mode",
    [
        "failure",
        "timeout",
        "closed-timeout",
        "empty-timeout",
        "busy-timeout",
        "missing",
    ],
)
def test_save_failure_retains_cause_and_owner_can_clean_partial_archive(
    tmp_path: Path, docker_save_child: list[str], mode: str
) -> None:
    """Failed children expose no private stderr and cannot obstruct owner cleanup."""
    command = (
        [str(tmp_path / "synthetic-private-missing")]
        if mode == "missing"
        else [*docker_save_child, mode]
    )
    with tempfile.TemporaryDirectory(dir=tmp_path) as temporary:
        directory = Path(temporary)
        archive = directory / "image.tar"
        with pytest.raises(NativeError) as failure:
            DockerImages(command).save(
                "sha256:fixture", archive, 0.3 if mode.endswith("timeout") else 5
            )
        assert "synthetic-private" not in str(failure.value)
        cause = failure.value.__cause__
        if mode == "failure":
            assert isinstance(cause, subprocess.CalledProcessError)
            assert cause.returncode == 17
        elif mode.endswith("timeout"):
            assert isinstance(cause, subprocess.TimeoutExpired)
        else:
            assert isinstance(cause, FileNotFoundError)
        assert archive.stat().st_uid == os.geteuid()
        assert archive.stat().st_mode & 0o777 == 0o600
        if mode in ("missing", "empty-timeout"):
            assert archive.read_bytes() == b""
        else:
            assert archive.read_bytes().startswith(b"\x1f\x8b\x08\x00")
        if mode != "missing":
            pid = int(Path(docker_save_child[1]).with_suffix(".pid").read_text())
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
    assert not directory.exists()


@pytest.mark.parametrize("mode", ["raw-limit", "raw-over", "encoded-over"])
def test_save_bounds_raw_producer_and_compressed_storage_before_writing(
    tmp_path: Path,
    docker_save_child: list[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """Compressible overflow cannot escape the raw cap or leave a live producer."""
    monkeypatch.setattr("batocera_gow.host.native_freshness.MAX_IMAGE_BYTES", 4096)
    archive = tmp_path / "image.tar.gz"
    images = DockerImages([*docker_save_child, mode])
    if mode == "raw-limit":
        images.save("sha256:fixture", archive, 5)
        assert gzip.decompress(archive.read_bytes()) == b"\0" * 4096
    else:
        message = "bounded raw archive size" if mode == "raw-over" else "bounded native"
        with pytest.raises(NativeError, match=message):
            images.save("sha256:fixture", archive, 0.3 if mode == "encoded-over" else 5)
    assert archive.stat().st_size <= 4096
    pid = int(Path(docker_save_child[1]).with_suffix(".pid").read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@pytest.fixture
def docker_archive_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> tuple[Path, Path, Path]:
    """Build a genuine one-layer Docker-save tar and an independent load consumer."""
    layer_bytes = io.BytesIO()
    with tarfile.open(fileobj=layer_bytes, mode="w") as layer:
        member = tarfile.TarInfo("usr/bin/fixture")
        payload = b"stock\x00\xffpayload\n"
        if getattr(request, "param", False):
            payload += random.Random(17).randbytes(3 * 1024**2)  # noqa: S311 - nonsecret fixture bytes.
            monkeypatch.setenv("BUILD_FIXTURE_WIDE_ARCHIVE", "1")
        member.size = len(payload)
        member.uid, member.gid, member.mode, member.mtime = 123, 456, 0o751, 1700000123
        layer.addfile(member, io.BytesIO(payload))
        link = tarfile.TarInfo("fixture-link")
        link.type, link.linkname = tarfile.SYMTYPE, "usr/bin/fixture"
        layer.addfile(link)
    layer_data = layer_bytes.getvalue()
    config_data = json.dumps(
        {
            "architecture": "amd64",
            "os": "linux",
            "rootfs": {
                "type": "layers",
                "diff_ids": ["sha256:" + hashlib.sha256(layer_data).hexdigest()],
            },
        }
    ).encode()
    config_name = hashlib.sha256(config_data).hexdigest() + ".json"
    manifest = json.dumps(
        [{"Config": config_name, "RepoTags": [], "Layers": ["layer/layer.tar"]}]
    ).encode()
    source = tmp_path / "original-docker-save.tar"
    with tarfile.open(source, "w") as archive:
        for name, data in (
            ("manifest.json", manifest),
            (config_name, config_data),
            ("layer/layer.tar", layer_data),
        ):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    receipt = tmp_path / "consumed-docker-save.json"
    child = tmp_path / "docker"
    install_executable("archive_transfer_docker.py", child)
    monkeypatch.setenv("BUILD_FIXTURE_ARCHIVE_SOURCE", str(source))
    monkeypatch.setenv("BUILD_FIXTURE_ARCHIVE_RECEIPT", str(receipt))
    monkeypatch.setenv(
        "BUILD_FIXTURE_SELECTED_IMAGE_ID", "sha256:" + config_name.removesuffix(".json")
    )
    return child, source, receipt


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


class SourceBoundNativeTransportWorld(NativeTransportWorld):
    """Observe constructor-declared image provenance, never requested expectations."""

    def __init__(self, build_id: str) -> None:
        """Keep independent native facts while selecting the fixture build."""
        super().__init__("none")
        self.build_id: str = build_id

    @override
    def inspection(self, request: dict[str, object]) -> dict[str, object]:
        """Retain fixed image/device facts while reporting this fixture's provenance."""
        result = super().inspection(request)
        container = record(result["container"])
        observed = record(container["Config"])
        environment = sequence(observed["Env"])
        for index, item in enumerate(environment):
            value = text(item)
            if value.startswith(
                ("GOW_NATIVE_TRANSPORT_BUILD_ID=", "GOW_NATIVE_KEYBOARD_BUILD_ID=")
            ):
                environment[index] = value.split("=", 1)[0] + "=" + self.build_id
        observed["Env"] = environment
        container["Config"] = observed
        result["container"] = container
        return result


def native_receiver_config() -> NativeConfig:
    """Reuse the native44 coordinator's successful independent-observation setup."""
    selection = ImageSelection("44", "v3", "stock-labwc")
    return replace(
        native_config(),
        image_selection=selection,
        catalog=load_catalog(
            Path("tests/assets/media/stock-es_systems-v44.cfg"), selection=selection
        ),
        requested_mode=ProducerMode(width=1280, height=720, refresh=60),
    )


def completed_native_receivers(
    directory: Path, config: NativeConfig
) -> tuple[dict[str, object], Path]:
    """Retain real coordinator reductions and raw bytes around external models."""
    directory.mkdir(mode=0o700)
    _, report = execute(
        tmp_path=directory,
        world=SourceBoundNativeTransportWorld(build_id=config.build_id),
        native_config=replace(config, selectors=("transport/lifecycle",)),
    )
    return report, directory / "output" / ("1" * 32) / "report.json"


class SessionWorld(MatrixWorld):
    """Keep session reservation independent from modeled per-case remote resources."""

    def __init__(
        self,
        *,
        mismatch: bool = False,
        native: bool = False,
        diagnostics: bool = True,
        build_id: str = "e" * 32,
    ) -> None:
        """Choose stock observations, including deliberately missing proof."""
        super().__init__()
        self.reservation_target: Target = Target(present=True)
        self.psx_cases: set[str] = set()
        self.receiver: str | None = None
        self.mismatch: bool = mismatch
        self.native: bool = native
        self.diagnostics: bool = diagnostics
        self.build_id = build_id

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch real session/coordinator requests at the external transport seam."""
        if (
            value["action"] in ("image_status", "image_capacity")
            or value.get("case_id") == "native-session-reservation"
        ):
            return self.reservation_target.request(value, timeout)
        if value["action"] == "allocate":
            self.receiver = None
            if "-psx-" in text(value["case_id"]):
                self.psx_cases.add(text(value["case_id"]))
        if value["action"] == "create":
            environment = sequence(record(record(value["payload"])["runner"])["env"])
            self.receiver = next(
                (
                    item.removeprefix("GOW_INPUT_TRIAL_CASE=")
                    for item in environment
                    if isinstance(item, str)
                    and item.startswith("GOW_INPUT_TRIAL_CASE=")
                ),
                None,
            )
        # Native stock observations must not inherit the legacy matrix inventory.
        result = (
            self.current.request(value, timeout)
            if value["action"] == "integrity"
            and isinstance(self.current, NativeReceiversWithoutDiagnosticsWorld)
            else super().request(value, timeout)
        )
        if value["action"] == "collect" and self.receiver is not None:
            self._receiver_evidence(result)
        if value["action"] == "collect" and "-psx-" in text(value["case_id"]):
            contents = record(result["files"])
            if (
                "selection.json" in contents
                and self.mismatch
                and len(self.psx_cases) > 1
            ):
                selected = record(
                    json.loads(base64.b64decode(text(contents["selection.json"])))
                )
                selected["entry"] = "psx/different-private-disc.cue"
                contents["selection.json"] = base64.b64encode(
                    json.dumps(selected).encode()
                ).decode()
                result["files"] = contents
        return result

    def _receiver_evidence(self, result: dict[str, object]) -> None:
        """Model a receiver's selected assertion and explicitly unexecuted siblings."""
        contents = record(result["files"])
        if "transport-probe.json" not in contents:
            return
        probe = record(
            json.loads(base64.b64decode(text(contents["transport-probe.json"])))
        )
        probe["cases"] = [
            row
            for row in sequence(probe["cases"])
            if record(row)["name"] == self.receiver
        ]
        probe["not_run_cases"] = [
            name for name in RECEIVER_CASES if name != self.receiver
        ]
        contents["transport-probe.json"] = base64.b64encode(
            json.dumps(probe).encode()
        ).decode()
        result["files"] = contents

    @override
    def _allocate_case(self, value: dict[str, object]) -> None:
        """Reuse independent native root/app observations for each owned display."""
        super()._allocate_case(value)
        if self.native and self.allocations[-1] in ("frontend", "receivers"):
            self.current = (
                SourceBoundNativeTransportWorld(build_id=self.build_id)
                if self.allocations[-1] == "frontend"
                or (self.diagnostics and value.get("transport_full") is True)
                else NativeReceiversWithoutDiagnosticsWorld()
            )
            self.current.clock = self.clock
            self.current.effects = self.effects
            self.current.requests = self.requests


class WorkflowRetentionTransport(FixtureTransport):
    """Use the real retention inspector alongside the modeled session boundary."""

    def __init__(self, *, world: SessionWorld, visibility: Path) -> None:
        """Run the real helper with a bounded owned proc/Docker view."""
        super().__init__(world)
        self.retention = RetentionTransport(visibility)

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Send only the original-resource observation to the real helper."""
        if value["action"] == "retention_inspect":
            return self.retention.request(value, timeout)
        return super().request(value, timeout)


def _settled_retention_history(history: Path, root: Path) -> tuple[Path, float]:
    request, state = cleanup_request(root, settled=False)
    assert not state.path.exists()
    original = {**record(request["retention_original"]), "target": "test-target"}
    with Artifacts(history, uuid.uuid4().hex) as artifacts:
        context = RunContext(
            artifacts,
            {
                "mode": "development",
                "target": "test-target",
                "target_kind": "ssh",
                "target_identity": None,
                "owned_requests": {},
                "host_root": str(root),
            },
        )
        context.state["retention_originals"] = [original]
        artifacts.put("failure.log", b"owned private failure")
        context.settled("failed", cleanup_complete=True)
        ended = context.state["ended_utc"]
        assert isinstance(ended, float)
        return artifacts.path, ended


@pytest.mark.parametrize("boundary", ["start", "between", "finish", "cleanup"])
def test_native_workflow_retires_due_owned_evidence_at_each_boundary(
    tmp_path: Path,
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    """Only the authorized workflow withdraws the owned bytes once due."""
    snapshot, _config, images, current = session_inputs
    root = tmp_path / "owned-target"
    original, ended = _settled_retention_history(current.history_root, root)
    payload = original / "failure.log"
    visibility = tmp_path / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    (proc / str(os.getpid())).symlink_to(
        Path("/proc") / str(os.getpid()), target_is_directory=True
    )
    references = scanner(visibility, proc, system, [])
    monkeypatch.setattr(
        integration_retention, "ReferenceScanner", lambda **_: references
    )
    passes: list[dict[str, object]] = []
    run_pass = integration_retention.DiagnosticRetention.workflow_pass

    def record_pass(
        retirement: integration_retention.DiagnosticRetention, history_root: Path
    ) -> list[dict[str, object]]:
        result = run_pass(retirement, history_root)
        passes.extend(result)
        return result

    monkeypatch.setattr(
        integration_retention.DiagnosticRetention, "workflow_pass", record_pass
    )
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    target_visibility = tmp_path / "target-visibility"
    target_visibility.mkdir()
    synthetic_proc(target_visibility)
    transport = WorkflowRetentionTransport(world=world, visibility=target_visibility)

    def retention_clock() -> float:
        due = (
            boundary in ("start", "cleanup")
            or (boundary == "between" and any(current.path.glob("*/report.json")))
            or (
                boundary == "finish"
                and (current.path / "session-report.json").is_file()
            )
        )
        return ended + (DEFAULT_EXPIRY_SECONDS + 1 if due else 1)

    monkeypatch.setattr(time, "time", retention_clock)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    with current:
        if boundary == "cleanup":
            current.close()
            result = reconcile_run(
                original,
                operation="cleanup",
                transport=transport,
                target=transport.target,
                authorized_target=transport.target,
                host_root=str(root),
                authorized_root=str(root),
                enabled=True,
            )
            assert result["status"] == "completed"
            assert result["test_execution_resumed"] is False
        else:
            session = NativeSession(
                snapshot=snapshot,
                config=replace(
                    native_receiver_config(),
                    build_id=snapshot.build_id,
                    host_root=str(root),
                    selectors=("transport/lifecycle",),
                ),
                transport=transport,
                images=images,
                artifacts=current,
            )
            with session:
                assert payload.exists() is (boundary != "start"), passes
                assert session.run("transport/lifecycle")["status"] == "passed"
                assert payload.exists() is (boundary == "finish"), passes
            assert (current.path / "session-report.json").is_file()
        assert not payload.exists(), passes
        assert (
            json.loads((original / "retention-outcome.json").read_bytes())["status"]
            == "retired"
        )


def test_native_session_combined_receivers_retains_independent_eight_phase_proof(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A complete receiver selection retains real reductions, not five pass flags."""
    snapshot, _config, images, artifacts = session_inputs
    config = replace(native_receiver_config(), build_id=snapshot.build_id)
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    try:
        with session:
            assert session.run("frontend/full")["status"] == "visual review pending"
            report = session.run("transport")
            assert report["status"] == "passed"
            assert [
                (record(row)["name"], record(row)["status"])
                for row in sequence(report["receiver_checks"])
            ] == [(name, "passed") for name in RECEIVER_CASES]
            receiver = record(sequence(report["cases"])[0])
            proof = record(receiver["native_transport"])
            expected = record(proof["expected"])
            owner = record(receiver["ownership"])
            assert owner["case_id"] == expected["run_id"]
            assert owner["container_id"] == expected["container_id"]
            directory = (
                artifacts.path
                / Path(
                    text(record(session.report_evidence["transport/lifecycle"])["path"])
                ).parent
                / text(receiver["artifact_directory"])
            )
            root_record = record(proof["root"])
            root_raw = (directory / text(root_record["raw_path"])).read_bytes()
            consumer_name = "receivers-native-transport-consumers-raw.json"
            consumer_raw = (directory / consumer_name).read_bytes()
            root_receipt = record(json.loads(root_raw))
            consumer_receipt = record(json.loads(consumer_raw))
            for key in (
                "run_id",
                "image",
                "build_id",
                "container_id",
                "home",
                "control",
            ):
                assert record(root_receipt["binding"])[key] == expected[key]
                assert record(consumer_receipt["binding"])[key] == expected[key]
            assert (
                record(record(root_receipt["preparation"])["final"])["source"]
                == expected["final_source"]
            )
            phases = (
                "normal-native-initial",
                "normal-x11-active",
                "normal-native-return",
                "hold-source",
                "remove-source",
                "hold-final",
                "remove-final",
                "complete",
            )
            assert (
                tuple(record(row)["name"] for row in sequence(root_receipt["cases"]))
                == phases
            )
            assert (
                tuple(
                    record(row)["name"] for row in sequence(consumer_receipt["cases"])
                )
                == phases
            )
            assert [record(row)["status"] for row in sequence(proof["checks"])] == [
                "passed"
            ] * 8
            captures = record(receiver["captures"])
            assert captures[text(root_record["raw_path"])] == root_record["raw_path"]
            assert captures[consumer_name] == consumer_name
            allocations = list(world.allocations)
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_frontend_receiver_gate"] is True
        assert aggregate["full_regression_gate"] is False
        assert aggregate["cleanup_complete"] is True
        assert world.allocations == allocations == ["frontend", "receivers"]
        assert world.removals == allocations
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    "selected",
    [(RECEIVER_CASES[0],), RECEIVER_CASES],
    ids=["single", "five-independent"],
)
def test_native_selected_receivers_do_not_supply_same_context_eight_proof(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    selected: tuple[str, ...],
) -> None:
    """A named subset stays selected; five separate owners still cannot supply eight."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(native=True, diagnostics=False, build_id=snapshot.build_id)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=replace(
            native_receiver_config(),
            build_id=snapshot.build_id,
            selectors=("frontend/full", *("receivers/" + name for name in selected)),
        ),
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    try:
        with session:
            assert session.run("frontend/full")["status"] == "visual review pending"
            for name in selected:
                report = session.run("receivers/" + name)
                assert report["status"] == "passed"
                assert [
                    (record(row)["name"], record(row)["status"])
                    for row in sequence(report["receiver_checks"])
                ] == [
                    (case, "passed" if case == name else "not-run")
                    for case in RECEIVER_CASES
                ]
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["status"] == "visual review pending"
        assert aggregate["full_frontend_receiver_gate"] is False
        assert aggregate["full_regression_gate"] is False
        assert aggregate["acceptance_complete"] is False
        assert aggregate["evidence_complete"] is True
        assert aggregate["cleanup_complete"] is True
        assert not list(artifacts.path.rglob("*native-transport*-raw.json"))
        assert world.allocations == ["frontend", *(["receivers"] * len(selected))]
        assert world.removals == world.allocations
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize("group_first", [True, False])
def test_native_receiver_group_and_selected_case_refuse_mixing_before_allocation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    *,
    group_first: bool,
) -> None:
    """An explicit complete or selected receiver run never authorizes a second form."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(
        native=True, diagnostics=group_first, build_id=snapshot.build_id
    )
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=replace(
            native_receiver_config(),
            build_id=snapshot.build_id,
            selectors=("receivers",),
        ),
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    first, second = (
        ("receivers", "receivers/" + RECEIVER_CASES[0])
        if group_first
        else ("receivers/" + RECEIVER_CASES[0], "receivers")
    )
    try:
        with session:
            assert session.run(first)["status"] == "passed"
            allocated = list(world.allocations)
            with pytest.raises(NativeError):
                session.run(second)
            assert (
                world.allocations
                == allocated
                == ["receivers"] * (5 if group_first else 1)
            )
        assert world.removals == allocated
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["cleanup_complete"] is True
    finally:
        artifacts.close()


@pytest.mark.parametrize("debug", ["0", "1"])
def test_session_consumes_recorded_case_selection_without_leaking_to_other_cases(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    debug: str,
) -> None:
    """Replay the selected media through normal case validation and private evidence."""
    snapshot, _config, images, artifacts = session_inputs
    selection_path = artifacts.path / "original-selection.json"
    selection_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "system": "nes",
                "entry": "nes/private-title.nes",
                "identity": "2" * 32,
                "members": [["private-title", [1, 2, 3, 4], 1]],
            }
        ),
        encoding="utf-8",
    )
    selection_path.chmod(0o600)
    selected = read_reproduction_record(selection_path)
    config = replace(
        matrix_config(),
        build_id=snapshot.build_id,
        case_selections={"nes/fceumm": selected},
        debug=debug,
    )
    world = SessionWorld()
    world.debug = debug
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    try:
        with session:
            assert session.run("frontend/full")["status"] == "visual review pending"
            assert session.run("snes/snes9x")["status"] == "passed"
            assert not any(
                request["action"] == "seed_selection" for request in world.requests
            )
            previous_effects = len(world.effects)
            report = session.run("nes/fceumm")
            assert report["status"] == "passed"
            evidence = record(session.report_evidence["nes/fceumm"])
            row = record(sequence(report["cases"])[0])
            directory = (artifacts.path / text(evidence["path"])).parent / text(
                row["artifact_directory"]
            )
            retained = read_reproduction_record(directory / "nes-fceumm-selection.json")
            assert retained == selected
            probe = record(
                json.loads((directory / "nes-fceumm-emulator-probe.json").read_bytes())
            )
            assert record(probe["media"])["identity"] == "2" * 32
            case_effects = world.effects[previous_effects:]
            assert case_effects.index("reproduction") < case_effects.index("input")
            created = [
                request for request in world.requests if request["action"] == "create"
            ]
            assert len(created) == 3
            assert all(
                "GOW_DEBUG=" + debug
                in sequence(record(record(request["payload"])["runner"])["env"])
                for request in created
            )
        assert (
            world.removals
            == world.allocations
            == [
                "frontend",
                "snes-snes9x",
                "nes-fceumm",
            ]
        )
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize("reverse", [False, True])
def test_session_subset_reuses_first_psx_selection_in_either_order_without_full_gate(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    *,
    reverse: bool,
) -> None:
    """Preserve renderer identity for a subset without qualifying nine variants."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    names = [
        "frontend/full",
        "transport/lifecycle",
        "nes/fceumm",
        "snes/snes9x",
        "megadrive/genesisplusgx",
        "atari2600/stella",
        "duckstation/opengl",
        "duckstation/vulkan",
        "xemu/stock",
    ]
    if reverse:
        names.reverse()
    session = NativeSession(
        snapshot,
        replace(matrix_config(), build_id=snapshot.build_id),
        FixtureTransport(world),
        images,
        artifacts,
    )
    try:
        with session:
            for name in names:
                report = session.run(name)
                assert report["status"] == (
                    "visual review pending" if name == "frontend/full" else "passed"
                )
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["full_frontend_receiver_gate"] is True
        assert aggregate["cleanup_complete"] is True
        assert len(sequence(aggregate["receiver_checks"])) == 5
        assert {record(row)["case_id"] for row in sequence(aggregate["cases"])} == set(
            names
        )
        assert [record(row)["case_id"] for row in sequence(aggregate["cases"])] == [
            case.id for case in resolve_selectors(tuple(names))
        ]
        seeded = [
            request
            for request in world.requests
            if request["action"] == "seed_selection"
        ]
        assert len(seeded) == 1
        assert record(seeded[0]["selection"])["entry"] == "psx/private-title.cue"
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        assert len(world.allocations) == len(world.removals) == 9
        for name in names:
            if name in ("frontend/full", "transport/lifecycle"):
                continue
            evidence = record(session.report_evidence[name])
            report = session.reports[name]
            row = record(sequence(report["cases"])[0])
            directory = (artifacts.path / str(evidence["path"])).parent
            path = directory / (text(row["legacy_name"]) + "-qualification.json")
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            proof = record(json.loads(path.read_text(encoding="utf-8")))
            assert record(proof["qualification"])["status"] == "qualified"
            assert proof["report"] == "report.json"
            observations = record(proof["observations"])
            assert observations["native_device_consumed"] is True
            assert observations["cleanup_complete"] is True
            assert observations["evidence_retained"] is True
    finally:
        artifacts.close()


@pytest.mark.parametrize(
    ("scope", "claim_review"),
    [("full", True), ("full", False), ("display", True)],
)
def test_session_complete_display_selection_cannot_award_full_gates(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    scope: str,
    *,
    claim_review: bool,
) -> None:
    """Actual selected bodies cannot supply the unrun inventory or a visual review."""
    snapshot, original_config, images, artifacts = session_inputs
    config = replace(
        native_receiver_config(),
        image=snapshot.image,
        source=original_config.source,
        build_id=snapshot.build_id,
        stock_sha256=original_config.stock_sha256,
        selectors=("frontend/" + scope, "transport/lifecycle"),
    )
    world = SessionWorld(native=True, build_id=snapshot.build_id)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=FixtureTransport(world),
        images=images,
        artifacts=artifacts,
    )
    try:
        session.prepare()
        frontend = session.run("frontend/" + scope)
        assert frontend["status"] == "visual review pending"
        frontend_case = record(sequence(frontend["cases"])[0])
        assert frontend_case["behavior"] == frontend_case["diagnostics"] == "passed"
        assert record(frontend_case["declaration"])["frontend_scope"] == scope
        assert ("keyboard-arm" in world.effects) is (scope == "full")
        receiver_report = session.run("transport/lifecycle")
        assert receiver_report["status"] == "passed"
        receiver_case = record(sequence(receiver_report["cases"])[0])
        assert [
            record(row)["status"]
            for row in sequence(record(receiver_case["native_transport"])["checks"])
        ] == ["passed"] * 8
        aggregate = session.finish()
        assert aggregate["schema"] == 3
        assert aggregate["status"] == "visual review pending"
        assert aggregate["evidence_complete"] is True
        assert aggregate["cleanup_complete"] is True
        assert aggregate["session_error"] is None
        assert aggregate["image"] == snapshot.image
        assert aggregate["build_id"] == snapshot.build_id
        assert aggregate["full_frontend_receiver_gate"] is (scope == "full")
        assert aggregate["full_regression_gate"] is False
        assert aggregate["acceptance_complete"] is False
        assert {record(row)["case_id"] for row in sequence(aggregate["cases"])} == {
            "frontend/" + scope,
            "transport/lifecycle",
        }
        assert len(sequence(aggregate["receiver_checks"])) == len(RECEIVER_CASES)
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        path = artifacts.path / "session-report.json"
        assert record(json.loads(path.read_bytes())) == aggregate
        assert validate_saved_run(path) == aggregate
        if claim_review:
            claimed = json.loads(path.read_bytes())
            claimed["cases"][0]["visual_acceptance"] = "accepted"
            path.write_bytes(json.dumps(claimed).encode())
            with pytest.raises(NativeError):
                validate_saved_run(path)
        else:
            assert_case_origins(aggregate, artifacts.path)
    finally:
        artifacts.close()


def assert_case_origins(aggregate: dict[str, object], root: Path) -> None:
    """Compact outcomes still refer to the complete original case rows."""
    origins = record(aggregate["report_evidence"])
    for summary in sequence(aggregate["cases"]):
        identifier = text(record(summary)["case_id"])
        _, original = read_bound_case_report(
            root=root,
            binding=record(origins[identifier]),
            case_id=identifier,
        )
        row = record(sequence(original["cases"])[0])
        assert record(summary)["status"] == row["status"]
        assert "artifact_directory" not in record(summary)


class PopulatedReceiverWorld(SessionWorld):
    """Send large bounded probe provenance over the existing transport fixture."""

    @override
    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        result = super().request(value, timeout)
        if value["action"] != "collect":
            return result
        files = record(result["files"])
        name = "transport-probe.json"
        if name in files:
            probe = record(json.loads(base64.b64decode(text(files[name]))))
            sample = "original fixture stream sample\n" * 1900
            probe["retained_operation_provenance"] = {
                "operations": [
                    {"stdout": sample, "ordinal": index} for index in range(180)
                ]
            }
            files[name] = base64.b64encode(json.dumps(probe).encode()).decode()
            result["files"] = files
        return result


def test_final_session_publication_indexes_large_owned_case_reports(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real quota accepts a small index even when duplicated rows cannot fit."""
    snapshot, _, images, artifacts = session_inputs
    identifier = "receivers/stock_context_pointer_button"
    config = replace(
        native_receiver_config(), build_id=snapshot.build_id, selectors=(identifier,)
    )
    world = PopulatedReceiverWorld(native=True, build_id=snapshot.build_id)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    try:
        with session:
            assert session.run(identifier)["status"] == "passed"
        path = artifacts.path / "session-report.json"
        result = json.loads(path.read_bytes())
        origin, original = read_bound_case_report(
            root=artifacts.path,
            binding=result["report_evidence"][identifier],
            case_id=identifier,
        )
        probe = record(record(sequence(original["cases"])[0])["report"])
        provenance = record(probe["retained_operation_provenance"])
        assert len(sequence(provenance["operations"])) == 180
        previous_shape = {"cases": original["cases"], "reports": {identifier: original}}
        assert len(json.dumps(previous_shape).encode()) > artifacts.limits.artifact
        assert len(path.read_bytes()) < 4096
        assert "reports" not in result
        assert "report" not in result["cases"][0]
        assert result["cleanup_complete"] is True
        assert result["full_regression_gate"] is False
        assert validate_saved_run(path) == result
        composed = compose_saved_runs((path,), require=(identifier,))
        assert composed["status"] == "passed"
        assert record(record(composed["case_origins"])[identifier])[
            "case_report"
        ] == str(origin)
        assert "original_runs" not in composed
        assert world.allocations == world.removals
    finally:
        artifacts.close()


def test_final_session_publication_refusal_survives_secondary_refusal(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real exclusive final-path collision remains primary after owned cleanup."""
    snapshot, config, images, artifacts = session_inputs
    world = SessionWorld()
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )

    def refused_emergency(**_facts: object) -> Path:
        raise OSError(errno.ENOSPC, "Independent publisher has no space")

    monkeypatch.setattr(
        native_preparation, "retain_emergency_failure", refused_emergency
    )
    try:
        session.prepare()
        artifacts.put("session-report.json", b'{"existing":"must remain untouched"}\n')
        with pytest.raises(FileExistsError) as refused:
            session.finish()
        assert refused.value.errno == errno.EEXIST
        assert any(
            "Independent publisher has no space" in note
            for note in refused.value.__notes__
        )
        assert (artifacts.path / "session-report.json").read_bytes() == (
            b'{"existing":"must remain untouched"}\n'
        )
        context = json.loads((artifacts.path / "run-context.json").read_bytes())
        assert context["original_failure"]["operation"] == "publish-session-report"
        assert context["original_failure"]["errno"] == errno.EEXIST
        assert context["status"] == "running"
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


def test_session_review_reopens_pinned_original_and_publishes_compact_result(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Record real retained review without approving an edited or foreign case."""
    snapshot, _, images, artifacts = session_inputs
    identifier = "frontend/full"
    config = replace(
        matrix_config(), build_id=snapshot.build_id, selectors=(identifier,)
    )
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    try:
        with NativeSession(
            snapshot, config, FixtureTransport(world), images, artifacts
        ) as session:
            assert session.run(identifier)["status"] == "visual review pending"
        aggregate = artifacts.path / "session-report.json"
        before = aggregate.read_bytes()
        index = json.loads(before)
        origin, _ = read_bound_case_report(
            root=artifacts.path,
            binding=index["report_evidence"][identifier],
            case_id=identifier,
        )
        original = origin.read_bytes()
        judgments: dict[str, object] = {
            "frontend-ready.png": {
                "accepted": True,
                "content": "frontend menu",
                "description": "The frontend system carousel is visible before input.",
            }
        }
        review = review_saved_case(
            report_path=origin,
            case_id=identifier,
            reviewer="agent:fixture",
            judgments=judgments,
        )
        with Artifacts(tmp_path / "resumed", "b" * 32) as derived:
            result = NativeSession.resume_review(
                snapshot=snapshot,
                session_path=aggregate,
                reviewed_paths=(review,),
                stock_manifest=snapshot.root / "output/build.json",
                build_id=snapshot.build_id,
                selection=config.image_selection,
                artifacts=derived,
            )
            assert result["status"] == "passed"
            assert result["packaged_acceptance"] is True
            assert result["full_regression_gate"] is False
            assert "reports" not in result
            assert (
                record(sequence(result["cases"])[0])["visual_acceptance"] == "accepted"
            )
            assert validate_saved_run(derived.path / "session-report.json") == result
        assert origin.read_bytes() == original
        assert aggregate.read_bytes() == before
        index["report_evidence"][identifier]["path"] = str(origin)
        aggregate.write_bytes(json.dumps(index).encode())
        with pytest.raises(NativeError, match="escapes"):
            compose_saved_runs((aggregate,), require=(identifier,))
        aggregate.write_bytes(before)
        metadata = origin.stat()
        origin.write_bytes(original.replace(b'"frontend/full"', b'"frontend/mull"', 1))
        os.utime(origin, ns=(metadata.st_atime_ns, metadata.st_mtime_ns))
        with pytest.raises(NativeError, match="artifact changed"):
            validate_saved_run(aggregate)
        with Artifacts(tmp_path / "resumed", "c" * 32) as refused:
            with pytest.raises(NativeError, match="artifact changed"):
                NativeSession.resume_review(
                    snapshot=snapshot,
                    session_path=aggregate,
                    reviewed_paths=(review,),
                    stock_manifest=snapshot.root / "output/build.json",
                    build_id=snapshot.build_id,
                    selection=config.image_selection,
                    artifacts=refused,
                )
            assert not (refused.path / "session-report.json").exists()
    finally:
        artifacts.close()


def test_session_rejects_cross_renderer_selection_mismatch_and_retains_failed_report(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A self-consistent second record cannot qualify a different renderer disc."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(mismatch=True)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot,
        replace(matrix_config(), build_id=snapshot.build_id),
        FixtureTransport(world),
        images,
        artifacts,
    )
    try:
        session.prepare()
        assert session.run("duckstation/opengl")["status"] == "passed"
        second = session.run("duckstation/vulkan")
        assert second["status"] == "failed"
        assert second["cleanup_complete"] is True
        aggregate = session.finish()
        assert aggregate["status"] == "failed"
        assert "different selected media" in str(aggregate["session_error"])
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["status"] == "failed"
        assert aggregate["cleanup_complete"] is True
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


def test_psx_selection_error_cannot_release_incomplete_cleanup_reservation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Combined media-validation and teardown failures retain the session barrier."""
    snapshot, _config, images, artifacts = session_inputs
    world = SessionWorld(mismatch=True)
    world.cleanup_failure_case = "psx-duckstation-vulkan"
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot,
        replace(matrix_config(), build_id=snapshot.build_id),
        FixtureTransport(world),
        images,
        artifacts,
    )
    try:
        session.prepare()
        assert session.run("duckstation/opengl")["status"] == "passed"
        second = session.run("duckstation/vulkan")
        assert second["status"] == "failed"
        returned = session.reports["duckstation/vulkan"]
        assert returned["cleanup_complete"] is False
        row = record(sequence(returned["cases"])[0])
        assert row["status"] == "failed"
        assert row["behavior"] == "passed"
        assert session.retain_reservation is True
        with pytest.raises(NativeError):
            session.run("frontend/full")
        aggregate = session.finish()
        assert aggregate["status"] == "failed"
        assert "native-session-reservation" in world.reservation_target.states
        assert world.reservation_target.states["foreign-state"] == "foreign-owner"
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is False
        assert aggregate["full_regression_gate"] is False
    finally:
        artifacts.close()


@pytest.mark.parametrize("prepared", [False, True])
@pytest.mark.parametrize(
    "identifier",
    [
        "duckstation/opengl",
        "duckstation/opengl/refusal/withhold-readiness",
    ],
)
def test_failed_gl_preparation_preserves_intent_without_provider_acceptance(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    identifier: str,
    *,
    prepared: bool,
) -> None:
    """Real private prepared records feed later preparation, not GPU acceptance."""

    class PairedSelectionSession(NativeSession):
        """Supply first-case evidence without running a provider observer."""

        def retain_first_case(self, report: dict[str, object]) -> None:
            """Retain the failed first case's prepared selection, if present."""
            self._retain_psx_selection(
                identifier=identifier, report=report, directory=artifacts.path
            )

    snapshot, _config, images, artifacts = session_inputs
    config = replace(matrix_config(), build_id=snapshot.build_id)
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = PairedSelectionSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    selected_record = None
    try:
        with session:
            with Artifacts(
                artifacts.path, "b" * 32, parent=artifacts, case_id=identifier
            ) as owner:
                owner.put(
                    "case-context.json",
                    json.dumps(
                        {
                            "case_id": identifier,
                            "image": config.image,
                        }
                    ).encode(),
                )
                if prepared:
                    library = snapshot.root / "library"
                    (library / "psx").mkdir(parents=True)
                    (library / "psx/private-disc.chd").write_bytes(b"synthetic fixture")
                    chosen = select_media(
                        inspect_media(load_catalog().system("psx"), library),
                        lambda _count: 0,
                    )
                    write_selection(
                        owner.path / "psx-duckstation-selection.json", chosen
                    )
                    selected_record = read_reproduction_record(
                        owner.path / "psx-duckstation-selection.json"
                    )
            failed: dict[str, object] = {
                "cases": [
                    {
                        "case_id": identifier,
                        "legacy_name": "psx-duckstation",
                        "status": "failed",
                        "behavior": "failed",
                        "artifact_directory": "b" * 32,
                    }
                ]
            }
            session.retain_first_case(failed)
            report = session.run("duckstation/vulkan")
            assert report["status"] != "passed"
            requested = list(
                artifacts.path.rglob("psx-duckstation-vulkan-requested-selection.json")
            )
            if prepared:
                assert len(requested) == 1
                assert read_reproduction_record(requested[0]) == selected_record
            else:
                assert requested == []
            origins = list(
                artifacts.path.rglob("psx-duckstation-vulkan-replay-origin.json")
            )
            assert len(origins) == 1
            origin = record(json.loads(origins[0].read_bytes()))
            assert origin["original_observed"] is None
            assert origin["comparison"] == (
                "explicit-request-unobserved" if prepared else "additional-content"
            )
            assert not any(
                request["action"] == "provider-observe" for request in world.requests
            )
    finally:
        artifacts.close()


def test_conflicting_paired_requests_refuse_before_session_allocation() -> None:
    """Conflicting explicit GL/Vulkan intent cannot enter preparation."""
    with pytest.raises(NativeError, match="same selected media"):
        replace(
            matrix_config(),
            case_selections={
                "duckstation/opengl": {
                    "schema": 1,
                    "system": "psx",
                    "identity": "a" * 32,
                },
                "duckstation/vulkan": {
                    "schema": 1,
                    "system": "psx",
                    "identity": "b" * 32,
                },
            },
        )


def test_same_backend_replay_requests_survive_session_and_provenance(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Positive and refusal recipes seed their own exact saved private request."""
    snapshot, _config, images, artifacts = session_inputs
    definitions = [
        get_case("nes/fceumm"),
        get_case("nes/fceumm/refusal/withhold-readiness"),
    ]
    config = replace(
        matrix_config(),
        build_id=snapshot.build_id,
        selectors=tuple(definition.id for definition in definitions),
    )
    rows = []
    source = artifacts.path / "original"
    source.mkdir(mode=0o700)
    for index, definition in enumerate(definitions):
        directory = source / str(index)
        directory.mkdir(mode=0o700)
        for filename, value in (
            ("case-context.json", {"case_id": definition.id}),
            (
                "nes-fceumm-requested-selection.json",
                {
                    "schema": 1,
                    "system": "nes",
                    "entry": "nes/private-title.nes",
                    "identity": str(index + 1) * 32,
                    "members": [["private-title", [1, 2, 3, 4], 1]],
                },
            ),
        ):
            path = directory / filename
            path.write_text(json.dumps(value), encoding="utf-8")
            path.chmod(0o600)
        rows.append({"case_id": definition.id, "artifact_directory": str(index)})
    report_path = source / "report.json"
    report_path.write_text(json.dumps({"cases": rows}), encoding="utf-8")
    report_path.chmod(0o600)
    replay = load_replay(
        path=source, definitions=definitions, selection=config.image_selection
    )
    config = replace(
        config,
        case_selections={
            identifier: value.requested for identifier, value in replay.items()
        },
        replay_origins={
            identifier: value.private_record() for identifier, value in replay.items()
        },
    )
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot, config, FixtureTransport(world), images, artifacts
    )
    try:
        with session:
            for definition in definitions:
                report = session.run(definition.id)
                assert report["cleanup_complete"] is True
                evidence = record(session.report_evidence[definition.id])
                row = record(sequence(report["cases"])[0])
                directory = (artifacts.path / text(evidence["path"])).parent / text(
                    row["artifact_directory"]
                )
                requested = read_reproduction_record(
                    directory / "nes-fceumm-requested-selection.json"
                )
                assert requested == replay[definition.id].requested
                origin = record(
                    json.loads(
                        (directory / "nes-fceumm-replay-origin.json").read_bytes()
                    )
                )
                assert origin["source"] == str(replay[definition.id].source)
                assert origin["original_requested"] == requested
                assert origin["original_observed"] is None
                assert origin["comparison"] == "saved-request-unobserved"
            seeded = [
                record(request["selection"])["identity"]
                for request in world.requests
                if request["action"] == "seed_selection"
            ]
            assert seeded == ["1" * 32, "2" * 32]
    finally:
        artifacts.close()
