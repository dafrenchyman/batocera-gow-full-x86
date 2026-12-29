"""Apply measured upload capacity and authorized workflow output cleanup."""

import json
import socket
import stat
import uuid
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path

import pytest

import batocera_gow.host.native.cli as native_cli
import batocera_gow.host.native.cli_configuration as native_cli_configuration
import batocera_gow.host.native.cli_execution as native_cli_execution
import batocera_gow.host.native.preparation.development as preparation_development
import batocera_gow.host.native.preparation.opening as native_preparation_opening
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.configuration import NativeConfig
from batocera_gow.host.native.session import NativeSession
from batocera_gow.host.native.transport import local as native_local
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.output import docker_endpoint as cleanup_module
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.output.retention import OutputRetention
from batocera_gow.host.output.workflow import WorkflowCleanup
from batocera_gow.host.qualification.admission import (
    BuildSnapshot,
    DockerImages,
    LocalImages,
    stock_inspection_scope,
)
from batocera_gow.host.settings import HostSettings
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.cleanup.image_fixtures import (
    ImageStore,
    actual_image,
    image_build,
)
from tests.integration.local.native.delivery.preparation_fixtures import Images
from tests.integration.local.native.delivery.target_fixtures import (
    DeviceFreeTarget,
    LocalPreflightTarget,
    PressureTarget,
)
from tests.integration.local.native.emulators.matrix_fixtures import matrix_config
from tests.integration.local.output.retention_fixtures import attempt, retention
from tests.integration.local.qualification.build_fixtures import checkout_tree


@pytest.mark.parametrize(
    ("outcome", "expect_retirement", "expect_stream"),
    [
        ("ordinary", False, False),
        ("unrelated", False, False),
        ("changed-daemon", False, False),
        ("changed-machine", False, False),
        ("changed-root", False, False),
        ("insufficient", True, False),
        ("fits", True, True),
        ("abundant", False, True),
    ],
)
def test_upload_preflight_requires_opt_in_and_measured_headroom(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    outcome: str,
    *,
    expect_retirement: bool,
    expect_stream: bool,
) -> None:
    """A nonforce outcome is not capacity; refuse before any stream that cannot fit."""
    snapshot, original, images, artifacts = session_inputs
    owner = retention(snapshot.root)
    obsolete = image_build(snapshot.root, ordinal="c")
    current = image_build(snapshot.root, ordinal="d")
    atomic_record(owner.output / "build-manifest.json", current)
    store = ImageStore()
    store.binding.update(
        machine={"boot_id": "fixture"},
        root_pin=[1, 2, 3, 4, 5],
        host_root=original.host_root,
    )
    for build in (obsolete, current):
        store.images[str(build["image_id"])] = actual_image(snapshot.root, build)
    store.intent = owner.output / "image-retirement" / ("c" * 64 + ".intent.json")
    extra, _ = attempt(owner, release="43.1")
    config = replace(original, session_required=False, selectors=())
    cleanup = WorkflowCleanup(
        output=owner,
        snapshot=snapshot,
        manifest=snapshot.root / "output/build.json",
        stock=snapshot.root / "output/stock-manifest.json",
        upload_api_socket=None if outcome == "ordinary" else "/owned/api.sock",
    )
    target = PressureTarget(images, store, outcome)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=target,
        images=images,
        artifacts=artifacts,
        workflow_cleanup=cleanup,
    )
    try:
        expected = nullcontext() if expect_stream else pytest.raises(NativeError)
        with expected, session:
            assert session.prepared
        assert target.loads == int(expect_stream)
        assert (str(obsolete["image_id"]) not in store.images) is expect_retirement
        assert str(current["image_id"]) in store.images
        assert store.intent.exists() is expect_retirement
        fresh_observations = 1 + int(expect_retirement) + int(expect_stream)
        assert len(target.capacities) == fresh_observations
        assert not (extra / "packaging-tiny/project.tar").exists()
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


def test_public_image_only_open_does_not_require_session_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The maintained authorized open seam works without device, media or Wolf data."""
    snapshot, manifest, stock = checkout_tree(tmp_path)
    configuration = matrix_config()
    contract = StockContract(configuration.image_selection)
    entries = dict(configuration.inventory)
    for name in (
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        "/usr/bin/udevadm",
        contract.launcher,
        contract.launcher_source,
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        contract.package_root + "/evmapy/controller.py",
        *contract.input_sources,
    ):
        entries[name] = {
            "type": stat.S_IFREG,
            "mode": 0o755,
            "uid": 0,
            "gid": 0,
            "size": 1,
            "link": "",
        }
    stock.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    root = tmp_path / "remote-state"
    root.mkdir()
    images = Images()
    images.integration_label = None
    target = DeviceFreeTarget(present=True, images=images)

    class ProvidedImages(DockerImages):
        def inspect(self, image: str) -> dict[str, object]:
            return images.inspect(image)

    class ProvidedTransport(SSHTransport):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            return target.request(value, timeout)

    monkeypatch.setattr(native_preparation_opening, "DockerImages", ProvidedImages)
    monkeypatch.setattr(preparation_development, "DockerImages", ProvidedImages)
    monkeypatch.setattr(native_preparation_opening, "SSHTransport", ProvidedTransport)
    monkeypatch.chdir(tmp_path)
    with socket.socket(socket.AF_UNIX) as endpoint:
        endpoint.bind("docker-fixture.sock")
    settings = HostSettings(
        {
            "BATOCERA_GOW_SSH_TARGET": "fixture-only",
            "BATOCERA_GOW_HOST_ROOT": str(root),
            "BATOCERA_GOW_BUILD_MANIFEST": str(manifest),
            "BATOCERA_GOW_STOCK_MANIFEST": str(stock),
            "BATOCERA_GOW_RUNTIME_ROOT": str(snapshot.runtime),
            "BATOCERA_GOW_OUTPUT": str(tmp_path / "private-results"),
            "DOCKER_HOST": "unix://" + str(tmp_path / "docker-fixture.sock"),
        }
    )
    with native_preparation_opening.open_native_session(
        settings,
        project_root=snapshot.root,
        authorized_target="fixture-only",
        authorized_root=str(root),
        enabled=True,
        worker_environment={},
        session_required=False,
    ) as session:
        assert session.config.roots is None
        assert session.config.render_node is None
        assert session.config.video_caps is None
        assert session.config.wolf_container is None
        assert session.config.api_socket is None
        assert session.config.profile is None
        assert session.preparation["reused"] is True
        assert session.config.selectors == ()
        assert session.config.session_required is False
        with pytest.raises(NativeError, match="system adapter"):
            session.run("frontend/full")
    assert target.states == {"foreign-state": "foreign-owner"}


def _preflight_stock(stock: Path, selector: str) -> None:
    selected = profile_selection("batocera-v43.1-generic")
    required, _prefixes = stock_inspection_scope(selected, (selector,))
    paths = {
        *required,
        StockContract(selected).package_root + "/evmapy/controller.py",
    }
    fixture = {"type": stat.S_IFREG, "mode": 0o755, "uid": 0, "gid": 0}
    atomic_record(stock, {"entries": dict.fromkeys(paths, fixture)})


def _workflow_cli_arguments(
    *, manifest: Path, stock: Path, snapshot: BuildSnapshot, namespace: str
) -> list[str]:
    return [
        "--project-root",
        str(snapshot.root),
        "--build-manifest",
        str(manifest),
        "--stock-manifest",
        str(stock),
        "--output",
        str(snapshot.root / "fixture-reports"),
        "--host-root",
        namespace,
        "--authorize-native",
        "--native-authorized-root",
        namespace,
    ]


@pytest.mark.parametrize("command", ["local", "upload", "denied", "list"])
def test_workflow_commands_reclaim_only_admitted_local_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    """Run the actual CLI with tiny owned payloads and a disposable target protocol."""
    snapshot, manifest, stock = checkout_tree(tmp_path)
    selector = "system/packaged-runtime"
    _preflight_stock(stock, selector)
    owner = retention(snapshot.root)
    old, _ = attempt(owner, release="44")
    keep, build = attempt(owner, release="43.1")
    document = record(json.loads(manifest.read_bytes()))
    document.update(artifact=build["artifact"], composition=build["composition"])
    atomic_record(manifest, document)
    images = Images()
    remote = DeviceFreeTarget(present=True, images=images)
    local = LocalPreflightTarget(present=True, images=images)

    class ProvidedImages(DockerImages):
        def inspect(self, image: str) -> dict[str, object]:
            return images.inspect(image)

    class ProvidedTransport(SSHTransport):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            return remote.request(value, timeout)

    def owned_output(
        *, root: Path, docker: list[str], environment: dict[str, str]
    ) -> OutputRetention:
        assert root == snapshot.root
        assert docker[-2:] == ["--host", environment["DOCKER_HOST"]]
        return owner

    monkeypatch.setattr(cleanup_module, "OutputRetention", owned_output)
    for image_owner in (
        native_cli_configuration,
        native_cli_execution,
        native_preparation_opening,
        preparation_development,
    ):
        monkeypatch.setattr(image_owner, "DockerImages", ProvidedImages)
    monkeypatch.setattr(native_preparation_opening, "SSHTransport", ProvidedTransport)
    monkeypatch.setattr(native_local, "LocalTransport", lambda _payload: local)
    monkeypatch.chdir(tmp_path)
    namespace = "/tmp/gow-native-" + uuid.uuid4().hex  # noqa: S108 - a route only, never allocated by this fixture.
    with socket.socket(socket.AF_UNIX) as endpoint:
        endpoint.bind("docker-fixture.sock")
    monkeypatch.setenv("DOCKER_HOST", "unix://" + str(tmp_path / "docker-fixture.sock"))
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    if command == "list":
        assert native_cli.main(["list", selector]) == 0
    else:
        common = _workflow_cli_arguments(
            manifest=manifest, stock=stock, snapshot=snapshot, namespace=namespace
        )
        if command == "upload":
            options = [
                "prepare-image",
                "--ssh-target",
                "fixture-only",
                "--native-authorized-target",
                "fixture-only",
            ]
            status = 0
        else:
            options = [
                "run",
                selector,
                "--target",
                "local",
                "--native-authorized-target",
                "wrong" if command == "denied" else "local",
            ]
            status = 2
        assert native_cli.main([*options, *common]) == status
    assert (old / "packaging-tiny/project.tar").exists() is (
        command in ("denied", "list")
    )
    assert (keep / "packaging-tiny/project.tar").is_file()
    assert (keep / "packaging-tiny/dependency.tar").is_file()
    assert (keep / "packaging-tiny/compiled.tar").is_file()
    assert "image_cleanup_remove" not in remote.actions + local.actions
    if command in ("denied", "list"):
        assert not remote.actions
        assert not local.actions
    else:
        assert "image_status" in remote.actions + local.actions
