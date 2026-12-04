"""Exercise preparation ownership and integrity through the transport boundary."""

import base64
import gzip
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import override

import pytest

from batocera_gow.host import native_preparation, native_remote
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_freshness import BuildSnapshot, DockerImages, LocalImages
from batocera_gow.host.native_integration import NativeConfig, read_reproduction_record
from batocera_gow.host.native_matrix import RECEIVER_CASES, visual_cases
from batocera_gow.host.native_preparation import NativeSession, require_authorization
from batocera_gow.host.native_remote import NativeError, record, sequence, text
from batocera_gow.provenance import INPUT_FILES
from batocera_gow.runtime.media_catalog import (
    emulator_case,
    emulator_cases,
    load_catalog,
)
from batocera_gow.runtime.mounted_media import ContentRoots
from batocera_gow.runtime.resolution_adapter import ProducerMode
from batocera_gow.runtime.selection import ImageSelection
from tests.integration.local.build_executable_fixtures import (
    FIXTURES,
    install_executable,
)
from tests.integration.local.test_native_integration import (
    MatrixWorld,
    NativeReceiversWithoutDiagnosticsWorld,
    NativeTransportWorld,
    execute,
    matrix_config,
)
from tests.integration.local.test_native_integration import (
    config as native_config,
)
from tests.integration.local.test_parent_input_gate import parent_gate_checks


class Images:
    """Supply a local immutable image and synthetic save archive without Docker."""

    def __init__(self, build_id: str = "f" * 32) -> None:
        """Observe only explicit saves through the local process boundary."""
        self.saves: int = 0
        self.build_id: str = build_id

    def inspect(self, image: str) -> dict[str, object]:
        """Observe only the requested immutable image."""
        return {
            "Id": image,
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

    def __init__(self, *, present: bool = False, failure: str = "") -> None:
        """Retain independent foreign state and injected boundary failures."""
        self.present: bool = present
        self.failure: str = failure
        self.states: dict[str, str] = {"foreign-state": "foreign-owner"}
        self.actions: list[str] = []
        self.archive: bytearray = bytearray()
        self.loads: int = 0
        self.preflight_protected: list[object] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Expose state and integrity results independently of host sequencing."""
        assert timeout > 0
        action = text(value["action"])
        self.actions.append(action)
        if action == "preflight":
            self.preflight_protected.append(value["protected"])
            return {"wolf_id": "f" * 64, "root_pin": [1, 2, 3, 4, 5]}
        if action == "snapshot":
            return {
                "health": {
                    "wolf_id": "f" * 64,
                    "wolf_started": "fixture-start",
                    "wolf_running": self.failure != "busy",
                    "pulse_socket": True,
                    "pulse_sinks": 1,
                    "pulse_sources": 1,
                },
                "session_count": 1 if self.failure == "busy" else 0,
                "lobbies": [],
                "containers": [],
            }
        if action == "image_status":
            return {"present": self.present, "image": value["image"]}
        if action == "image_load":
            assert 0 < native_remote.number(value["timeout"]) <= timeout
        return self._owned_request(value, action)

    def _owned_request(
        self, value: dict[str, object], action: str
    ) -> dict[str, object]:
        """Model only owner-validated transfer and disposable-state operations."""
        name = text(value["case_id"])
        owner = text(value["token"])
        if action == "allocate":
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
        if action == "remove_state":
            if self.failure == "cleanup" and name != "native-session-reservation":
                msg = "Owned cleanup unresolved"
                raise NativeError(msg)
            del self.states[name]
            return {"removed": True}
        if action == "image_chunk":
            if self.failure == "chunk":
                msg = "Transfer interrupted after allocation"
                raise NativeError(msg)
            assert value["offset"] == len(self.archive)
            self.archive.extend(base64.b64decode(text(value["data"]), validate=True))
            return {"offset": len(self.archive)}
        if action == "image_load":
            assert value["offset"] == len(self.archive)
            assert "sha256" not in value
            self.loads += 1
            self.present = True
            return {
                "image": "sha256:" + "e" * 64
                if self.failure == "identity"
                else value["image"]
            }
        msg = "Unexpected preparation effect"
        raise AssertionError(msg)


class FilesystemOperations(native_remote.Operations):
    """Replace only live service observations, retaining checked file operations."""

    def snapshot(self) -> dict[str, object]:
        """Report no local fixture containers or lobbies using disposable state."""
        return {"session_count": 0, "lobbies": [], "containers": []}

    def verified_image(self) -> dict[str, object]:
        """Supply the fixture image identity after the real local load child."""
        return {"Id": "sha256:" + "a" * 64}


class FilesystemTarget(Target):
    """Deliver host requests to actual owned-state and image-file operations."""

    def __init__(self, root: Path, *, busy_after_chunk: bool) -> None:
        """Keep external service observations independent of filesystem admission."""
        super().__init__()
        self.root: Path = root
        self.busy_after_chunk: bool = busy_after_chunk
        self.offsets: list[int] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Use checked dispatch for allocation, transfer, loading and cleanup."""
        action = text(value["action"])
        if action == "preflight":
            self.actions.append(action)
            return {
                "wolf_id": "f" * 64,
                "root_pin": native_remote.identity(self.root.stat()),
            }
        if action == "snapshot" and self.busy_after_chunk and self.offsets:
            self.actions.append(action)
            return {
                "session_count": 1,
                "lobbies": [],
                "containers": [],
                "health": {
                    "wolf_id": "f" * 64,
                    "wolf_started": "fixture-start",
                    "wolf_running": False,
                    "pulse_socket": True,
                    "pulse_sinks": 1,
                    "pulse_sources": 1,
                },
            }
        return super().request(value, timeout)

    def _owned_request(
        self, value: dict[str, object], action: str
    ) -> dict[str, object]:
        """Apply production marker, inode, offset and cleanup checks."""
        result = FilesystemOperations(value).dispatch()
        if action == "image_chunk":
            offset = result["offset"]
            assert isinstance(offset, int)
            self.offsets.append(offset)
        return result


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
        assert aggregate["schema"] == 2
        assert aggregate["image"] == snapshot.image
        assert aggregate["build_id"] == snapshot.build_id
        assert "drift" not in aggregate
        assert target.states == {"foreign-state": "foreign-owner"}
    finally:
        artifacts.close()


@pytest.mark.parametrize("busy_after_chunk", [False, True])
def test_large_archive_preparation_consumes_checked_chunks_and_cleans_partial_state(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    busy_after_chunk: bool,
) -> None:
    """Load exact multichunk bytes locally or refuse new contention before append."""
    snapshot, config, _images, artifacts = session_inputs
    source = tmp_path / "archive.bin"
    with source.open("wb") as stream:
        for _ in range(65):
            stream.write(os.urandom(1024**2))
        stream.write(b"\x00\xfflast-chunk\n")
    receipt = tmp_path / "load-receipt"
    executable = tmp_path / "docker"
    install_executable("large_transfer_docker.py", executable)
    monkeypatch.setenv("BUILD_FIXTURE_ARCHIVE_SOURCE", str(source))
    monkeypatch.setenv("BUILD_FIXTURE_ARCHIVE_RECEIPT", str(receipt))
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    root = tmp_path / "shared"
    foreign = root / "test-runs/foreign-state"
    foreign.mkdir(parents=True)
    (foreign / ".native-owner").write_bytes(b"foreign-owner")
    config = replace(
        config,
        host_root=str(root),
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
        # Coverage traces every character of this fixture's 89-MiB base64 request.
        # Retain checked dispatch and full chunks within a finite local budget.
        budgets=replace(config.budgets, call=60),
    )
    target = FilesystemTarget(root, busy_after_chunk=busy_after_chunk)
    session = NativeSession(
        snapshot, config, target, DockerImages([str(executable)]), artifacts
    )
    try:
        if busy_after_chunk:
            with (
                pytest.raises(InterruptedError, match="Wolf/Pulse health"),
                session,
            ):
                pytest.fail(
                    "Infrastructure failure after partial upload must refuse setup"
                )
            assert target.offsets == [67108864]
            assert not receipt.exists()
            assert "image_load" not in target.actions
        else:
            with session:
                assert session.preparation["status"] == "passed"
                consumed = record(json.loads(receipt.read_bytes()))
                assert target.offsets == [67108864, consumed["encoded_bytes"]]
                assert consumed["raw_bytes"] == source.stat().st_size
                assert session.preparation["archive_bytes"] == consumed["encoded_bytes"]
            for index, action in enumerate(target.actions):
                if action in {"image_chunk", "image_load"}:
                    assert target.actions[index - 1] == "snapshot"
        assert (foreign / ".native-owner").read_bytes() == b"foreign-owner"
        assert list((root / "test-runs").iterdir()) == [foreign]
        assert not list(artifacts.path.glob("native-image-*"))
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is True
        assert aggregate["full_regression_gate"] is False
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


@pytest.mark.parametrize("mode", ["success", "failure"])
def test_session_owns_real_save_archive_cleanup(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    docker_save_child: list[str],
    mode: str,
) -> None:
    """Preparation consumes real child bytes and removes owned storage on failure."""
    snapshot, config, _, artifacts = session_inputs
    images = DockerImages([*docker_save_child, mode])
    target = Target()
    try:
        if mode == "success":
            with NativeSession(snapshot, config, target, images, artifacts):
                assert gzip.decompress(target.archive) == b"archive\x00\xff\n"
                assert target.loads == 1
        else:
            with (
                pytest.raises(NativeError),
                NativeSession(snapshot, config, target, images, artifacts),
            ):
                pytest.fail("Failed save must not yield")
            assert target.archive == b""
            assert target.loads == 0
        assert not list(artifacts.path.glob("native-image-*"))
        assert target.states == {"foreign-state": "foreign-owner"}
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is True
    finally:
        artifacts.close()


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
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Path, Path]:
    """Build a genuine one-layer Docker-save tar and an independent load consumer."""
    layer_bytes = io.BytesIO()
    with tarfile.open(fileobj=layer_bytes, mode="w") as layer:
        member = tarfile.TarInfo("usr/bin/fixture")
        payload = b"stock\x00\xffpayload\n"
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
    return child, source, receipt


@pytest.mark.parametrize("malformed", [False, True])
def test_session_checked_load_consumes_compressed_docker_tar_and_preserves_metadata(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    docker_archive_child: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    malformed: bool,
) -> None:
    """Real save/load children preserve exact tar bytes or fail with owned cleanup."""
    snapshot, config, _, artifacts = session_inputs
    executable, source, receipt = docker_archive_child
    if malformed:
        source.write_bytes(b"malformed Docker-save bytes\x00\xff")
    monkeypatch.setenv("PATH", str(executable.parent) + os.pathsep + os.environ["PATH"])
    root = tmp_path / "shared"
    foreign = root / "test-runs/foreign-state"
    foreign.mkdir(parents=True)
    (foreign / ".native-owner").write_bytes(b"foreign-owner")
    config = replace(
        config, host_root=str(root), uid=os.getuid() or 1000, gid=os.getgid() or 1000
    )
    target = FilesystemTarget(root, busy_after_chunk=False)
    session = NativeSession(
        snapshot, config, target, DockerImages([str(executable)]), artifacts
    )
    try:
        if malformed:
            with pytest.raises(NativeError, match="Bounded image load failed"), session:
                pytest.fail("Malformed Docker-save output must not pass preparation")
            assert not receipt.exists()
        else:
            with session:
                consumed = record(json.loads(receipt.read_bytes()))
                assert consumed["raw_bytes"] == source.stat().st_size
                assert session.preparation["archive_bytes"] == consumed["encoded_bytes"]
                assert session.preparation["status"] == "passed"
        assert (foreign / ".native-owner").read_bytes() == b"foreign-owner"
        assert list((root / "test-runs").iterdir()) == [foreign]
        assert not list(artifacts.path.glob("native-image-*"))
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is True
        assert aggregate["full_regression_gate"] is False
    finally:
        artifacts.close()


class TransferClock:
    """Advance only the session's clock, leaving real subprocess timers untouched."""

    def __init__(self) -> None:
        """Start a deterministic transfer with no elapsed inter-operation delay."""
        self.value: float = 1000.0
        self.pending: float = 0.0

    def monotonic(self) -> float:
        """Apply accumulated upload time at the next session decision boundary."""
        self.value += self.pending
        self.pending = 0.0
        return self.value

    def now(self) -> float:
        """Observe ordinary coordinator calls without advancing their duration."""
        return self.value

    def sleep(self, seconds: float) -> None:
        """Advance bounded coordinator observations without real sleeps."""
        self.value += seconds


class TimedFilesystemTarget(FilesystemTarget):
    """Measure load allowances while consuming actual checked archive operations."""

    def __init__(
        self,
        root: Path,
        clock: TransferClock,
        timing: tuple[float, float, float],
        failure: NativeError | None,
    ) -> None:
        """Inject upload, final discovery and load elapsed seconds at their seams."""
        super().__init__(root, busy_after_chunk=False)
        self.clock: TransferClock = clock
        self.timing: tuple[float, float, float] = timing
        self.load_failure: NativeError | None = failure
        self.load_allowances: list[tuple[object, float]] = []

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch real file effects before simulating response delay or loss."""
        action = text(value["action"])
        if action == "image_load":
            self.load_allowances.append((value["timeout"], timeout))
        result = super().request(value, timeout)
        if action == "image_chunk":
            # Elapsed upload time is observed between the completed chunk call
            # and the session's final discovery, not inside an ordinary call.
            self.clock.pending = self.timing[0]
        elif action == "snapshot" and self.offsets:
            self.clock.value += self.timing[1]
        elif action == "image_load":
            self.clock.value += self.timing[2]
            if self.load_failure is not None:
                raise self.load_failure
        return result


@pytest.mark.parametrize(
    "scenario",
    [
        ((895.0, 3.0, 1.0), 2.0, ""),
        ((0.0, 3.0, 1.0), 300.0, ""),
        ((895.0, 5.0, 0.0), None, "deadline"),
        ((895.0, 3.0, 2.0), 2.0, "deadline"),
        ((0.0, 3.0, 300.0), 300.0, "deadline"),
        ((895.0, 3.0, 3.0), 2.0, "transport"),
    ],
    ids=[
        "discovery-reduces-load-budget",
        "within-budget-load-capped-at-300",
        "discovery-exhausts-whole-budget",
        "successful-load-at-whole-deadline",
        "successful-load-at-load-ceiling",
        "late-transport-error-preserved",
    ],
)
def test_session_load_respects_absolute_transfer_deadline(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    docker_archive_child: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    scenario: tuple[tuple[float, float, float], float | None, str],
) -> None:
    """Discovery and late load responses cannot endorse expired preparation."""
    timing, allowance, failure = scenario
    snapshot, config, _, artifacts = session_inputs
    executable, source, receipt = docker_archive_child
    monkeypatch.setenv("PATH", str(executable.parent) + os.pathsep + os.environ["PATH"])
    root = tmp_path / "shared"
    foreign = root / "test-runs/foreign-state"
    foreign.mkdir(parents=True)
    (foreign / ".native-owner").write_bytes(b"foreign-owner")
    config = replace(
        config, host_root=str(root), uid=os.getuid() or 1000, gid=os.getgid() or 1000
    )
    clock = TransferClock()
    monkeypatch.setattr(native_preparation, "time", clock)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: clock)
    original = NativeError("Load response lost after checked consumption")
    target = TimedFilesystemTarget(
        root, clock, timing, original if failure == "transport" else None
    )
    session = NativeSession(
        snapshot, config, target, DockerImages([str(executable)]), artifacts
    )
    try:
        if failure:
            message = "deadline expired" if failure == "deadline" else str(original)
            with pytest.raises(NativeError, match=message) as caught, session:
                pytest.fail("Expired or failed load must not yield a prepared session")
            if failure == "transport":
                assert caught.value is original
            assert session.preparation["status"] != "passed"
            with pytest.raises(NativeError, match="not ready"):
                session.run("frontend")
        else:
            with session:
                assert session.preparation["status"] == "passed"
        assert target.load_allowances == (
            [] if allowance is None else [(allowance, allowance)]
        )
        assert receipt.exists() is (allowance is not None)
        if receipt.exists():
            consumed = record(json.loads(receipt.read_bytes()))
            assert consumed["raw_bytes"] == source.stat().st_size
        assert target.actions[target.actions.index("image_chunk") - 1] == "snapshot"
        if "image_load" in target.actions:
            assert target.actions[target.actions.index("image_load") - 1] == "snapshot"
        assert (foreign / ".native-owner").read_bytes() == b"foreign-owner"
        assert list((root / "test-runs").iterdir()) == [foreign]
        assert not list(artifacts.path.glob("native-image-*"))
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is True
        assert aggregate["full_regression_gate"] is False
        if failure:
            assert aggregate["status"] == "failed"
            assert aggregate["evidence_complete"] is False
            assert record(aggregate["preparation"])["status"] != "passed"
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
        assert aggregate["emulator_exit_coverage"] == "No emulator exit coverage"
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
        tier="mrboom-smoke",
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


@pytest.mark.parametrize("failure", ["chunk", "identity", "busy"])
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
            session.run("frontend")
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
        with pytest.raises(NativeError, match="cleanup"), session:
            pytest.fail("Uncertain allocation must not yield")
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is False
        assert aggregate["status"] == "failed"
        assert aggregate["reservation"] is not None
        assert "native-session-reservation" in target.states
        assert target.states["foreign-state"] == "foreign-owner"
        assert "remove_state" not in target.actions
        if failure == "lost-transfer-allocation":
            transfer = record(record(aggregate["preparation"])["transfer"])
            assert transfer["case_id"] in target.states
            assert transfer["pin"] is None
            assert transfer["cleanup_complete"] is False
        with pytest.raises(NativeError):
            session.run("frontend")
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
            if value.startswith("GOW_NATIVE_TRANSPORT_BUILD_ID="):
                environment[index] = "GOW_NATIVE_TRANSPORT_BUILD_ID=" + self.build_id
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
        requested_mode=ProducerMode(width=1, height=1, refresh=120),
    )


def completed_native_receivers(
    directory: Path, config: NativeConfig
) -> tuple[dict[str, object], Path]:
    """Retain real coordinator reductions and raw bytes around external models."""
    directory.mkdir(mode=0o700)
    _, report = execute(
        tmp_path=directory,
        world=SourceBoundNativeTransportWorld(build_id=config.build_id),
        native_config=replace(config, tier="receiver-smoke"),
    )
    return report, directory / "output" / ("1" * 32) / "report.json"


class SessionWorld(MatrixWorld):
    """Keep session reservation independent from modeled per-case remote resources."""

    def __init__(
        self, *, mismatch: bool = False, native: bool = False, diagnostics: bool = True
    ) -> None:
        """Choose stock observations, including deliberately missing proof."""
        super().__init__()
        self.reservation_target: Target = Target(present=True)
        self.psx_cases: set[str] = set()
        self.receiver: str | None = None
        self.mismatch: bool = mismatch
        self.native: bool = native
        self.diagnostics: bool = diagnostics

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch real session/coordinator requests at the external transport seam."""
        if (
            value["action"] == "image_status"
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
        if value["action"] == "inspect" and self.receiver is not None:
            container = record(result["container"])
            configuration = record(container["Config"])
            configuration["Env"] = [
                *sequence(configuration["Env"]),
                "GOW_INPUT_TRIAL_CASE=" + self.receiver,
            ]
            container["Config"] = configuration
            result["container"] = container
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
                NativeTransportWorld("none")
                if self.diagnostics or self.allocations[-1] == "frontend"
                else NativeReceiversWithoutDiagnosticsWorld()
            )
            self.current.clock = self.clock
            self.current.effects = self.effects
            self.current.requests = self.requests


def test_native_session_combined_receivers_retains_independent_eight_phase_proof(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A complete receiver selection retains real reductions, not five pass flags."""
    snapshot, _config, images, artifacts = session_inputs
    config = native_receiver_config()
    world = SessionWorld(native=True)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=world,
        images=images,
        artifacts=artifacts,
    )
    try:
        with session:
            assert session.run("frontend")["status"] == "passed"
            report = session.run("receivers")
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
                    text(record(session.report_evidence["receivers"])["path"])
                ).parent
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
        assert record(aggregate["coverage"])["selected_definition_count"] == 0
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
    world = SessionWorld(native=True, diagnostics=False)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=native_receiver_config(),
        transport=world,
        images=images,
        artifacts=artifacts,
    )
    try:
        with session:
            assert session.run("frontend")["status"] == "passed"
            for name in selected:
                report = session.run(name)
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
        assert aggregate["selection_status"] == "passed"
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
    world = SessionWorld(native=True, diagnostics=group_first)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(
        snapshot=snapshot,
        config=native_receiver_config(),
        transport=world,
        images=images,
        artifacts=artifacts,
    )
    first, second = (
        ("receivers", RECEIVER_CASES[0])
        if group_first
        else (RECEIVER_CASES[0], "receivers")
    )
    try:
        with session:
            assert session.run(first)["status"] == "passed"
            allocated = list(world.allocations)
            with pytest.raises(NativeError):
                session.run(second)
            assert world.allocations == allocated == ["receivers"]
        assert world.removals == allocated
        assert world.reservation_target.states == {"foreign-state": "foreign-owner"}
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["cleanup_complete"] is True
    finally:
        artifacts.close()


def test_session_consumes_recorded_case_selection_without_leaking_to_other_cases(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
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
    config = replace(matrix_config(), case_selections={"nes-fceumm": selected})
    world = SessionWorld()
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: world.clock)
    session = NativeSession(snapshot, config, world, images, artifacts)
    try:
        with session:
            assert session.run("frontend")["status"] == "passed"
            assert session.run("snes-snes9x")["status"] == "passed"
            assert not any(
                request["action"] == "seed_selection" for request in world.requests
            )
            previous_effects = len(world.effects)
            report = session.run("nes-fceumm")
            assert report["status"] == "passed"
            evidence = record(session.report_evidence["nes-fceumm"])
            directory = (artifacts.path / text(evidence["path"])).parent
            retained = read_reproduction_record(directory / "nes-fceumm-selection.json")
            assert retained == selected
            probe = record(
                json.loads((directory / "nes-fceumm-emulator-probe.json").read_bytes())
            )
            assert record(probe["media"])["identity"] == "2" * 32
            case_effects = world.effects[previous_effects:]
            assert case_effects.index("reproduction") < case_effects.index("input")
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
        "frontend",
        "receivers",
        *(
            case.identifier
            for case in emulator_cases(matrix_config().image_selection)
            if case.system not in ("mrboom", "xbox360")
        ),
    ]
    if reverse:
        names.reverse()
    session = NativeSession(snapshot, matrix_config(), world, images, artifacts)
    try:
        with session:
            for name in names:
                assert session.run(name)["status"] == "passed"
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["full_frontend_receiver_gate"] is True
        assert aggregate["cleanup_complete"] is True
        assert len(sequence(aggregate["receiver_checks"])) == 5
        assert len(sequence(aggregate["regression_matrix"])) == 8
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
            if name in ("frontend", "receivers"):
                continue
            evidence = record(session.report_evidence[name])
            directory = (artifacts.path / str(evidence["path"])).parent
            path = directory / (name + "-qualification.json")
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
    ("scope", "full_gate", "reviewed", "status"),
    [
        ("full", True, True, "passed"),
        ("full", True, False, "failed"),
        ("display", False, True, "failed"),
    ],
)
def test_session_complete_display_selection_cannot_award_full_gates(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    scope: str,
    *,
    full_gate: bool,
    reviewed: bool,
    status: str,
) -> None:
    """Aggregate modeled passing reports through real freshness and owned cleanup."""
    snapshot, original_config, images, artifacts = session_inputs
    config = replace(
        native_receiver_config(),
        image=snapshot.image,
        source=original_config.source,
        build_id=original_config.build_id,
        stock_sha256=original_config.stock_sha256,
        frontend_scope=scope,
    )
    target = Target(present=True)
    session = NativeSession(
        snapshot=snapshot,
        config=config,
        transport=target,
        images=images,
        artifacts=artifacts,
    )
    session.parent_input = parent_gate_checks(
        artifacts.path / "parent-fixture",
        image=snapshot.image,
        build_id=snapshot.build_id,
    )
    try:
        session.prepare()
        session.run("parent-input")
        # These are validated-report models, not stock/native execution proof.
        for name in (
            "frontend",
            *(
                case.identifier
                for case in emulator_cases(session.config.image_selection)
            ),
        ):
            session.reports[name] = {
                "status": "passed",
                "cases": [
                    {
                        "name": name,
                        "status": "passed",
                        "visual_acceptance": ("accepted" if reviewed else "unreviewed")
                        if name in visual_cases(session.config.image_selection)
                        else "not-required",
                    }
                ],
                "evidence_complete": True,
                "cleanup_complete": True,
            }
        receiver_report, receiver_path = completed_native_receivers(
            artifacts.path / "complete-receivers", config
        )
        assert receiver_report["diagnostic_only"] is (scope == "display")
        session.reports["receivers"] = receiver_report
        session.report_evidence["receivers"] = {
            "path": receiver_path.relative_to(artifacts.path).as_posix(),
        }
        receiver_case = record(sequence(receiver_report["cases"])[0])
        assert [
            record(row)["status"]
            for row in sequence(record(receiver_case["native_transport"])["checks"])
        ] == ["passed"] * 8
        aggregate = session.finish()
        assert aggregate["selection_status"] == ("passed" if full_gate else "failed")
        assert aggregate["evidence_complete"] is full_gate
        assert aggregate["cleanup_complete"] is True
        assert aggregate["session_error"] is None
        assert aggregate["schema"] == 2
        assert aggregate["image"] == snapshot.image
        assert aggregate["build_id"] == snapshot.build_id
        assert aggregate["aggregation_errors"] == []
        assert aggregate["full_frontend_receiver_gate"] is full_gate
        assert aggregate["full_regression_gate"] is (full_gate and reviewed)
        assert aggregate["acceptance_complete"] is (full_gate and reviewed)
        assert aggregate["status"] == status
        assert all(
            record(row)["status"] == "passed"
            for row in sequence(aggregate["regression_matrix"])
        )
        assert len(sequence(aggregate["receiver_checks"])) == len(RECEIVER_CASES)
        assert target.states == {"foreign-state": "foreign-owner"}
        assert (
            record(json.loads((artifacts.path / "session-report.json").read_bytes()))
            == aggregate
        )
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
    session = NativeSession(snapshot, matrix_config(), world, images, artifacts)
    try:
        session.prepare()
        assert session.run("psx-duckstation")["status"] == "passed"
        with pytest.raises(NativeError, match="different selected media"):
            session.run("psx-duckstation-vulkan")
        with pytest.raises(NativeError, match="different selected media"):
            session.finish()
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["full_regression_gate"] is False
        assert aggregate["selection_status"] == "failed"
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
    session = NativeSession(snapshot, matrix_config(), world, images, artifacts)
    try:
        session.prepare()
        assert session.run("psx-duckstation")["status"] == "passed"
        with pytest.raises(NativeError, match="different selected media"):
            session.run("psx-duckstation-vulkan")
        returned = session.reports["psx-duckstation-vulkan"]
        assert returned["cleanup_complete"] is False
        assert record(sequence(returned["cases"])[0])["status"] == "passed"
        assert session.retain_reservation is True
        with pytest.raises(NativeError):
            session.run("frontend")
        with pytest.raises(NativeError):
            session.finish()
        assert "native-session-reservation" in world.reservation_target.states
        assert world.reservation_target.states["foreign-state"] == "foreign-owner"
        aggregate = record(
            json.loads((artifacts.path / "session-report.json").read_bytes())
        )
        assert aggregate["cleanup_complete"] is False
        assert aggregate["full_regression_gate"] is False
    finally:
        artifacts.close()
