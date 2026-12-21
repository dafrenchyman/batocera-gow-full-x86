"""Exercise continuous delivery through real local child and filesystem protocols."""

import base64
import copy
import errno
import fcntl
import json
import os
import random
import shutil
import socket
import stat
import sys
import tarfile
import tempfile
import time
import uuid
import zlib
from collections.abc import Iterator
from contextlib import nullcontext
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from typing import cast

import pytest

from batocera_gow.host import (
    cleanup as cleanup_module,
)
from batocera_gow.host import (
    native_delivery,
    native_image_archive,
    native_integration,
    native_local,
    native_preparation,
    native_remote,
)
from batocera_gow.host.cleanup import WorkflowCleanup
from batocera_gow.host.native_artifacts import Artifacts
from batocera_gow.host.native_delivery import (
    deliver_image,
    image_load_phases,
    local_evidence_admission,
    local_storage_admission,
)
from batocera_gow.host.native_freshness import (
    BuildSnapshot,
    DockerImages,
    LocalImages,
    stock_inspection_scope,
)
from batocera_gow.host.native_integration import Coordinator, NativeConfig, SSHTransport
from batocera_gow.host.native_preparation import NativeSession
from batocera_gow.host.native_remote import (
    ImageDeliveryError,
    NativeError,
    Operations,
    OwnedState,
    StorageAdmissionError,
    admit_storage,
    image_identity,
    number,
    record,
    sequence,
    storage_observation,
    text_number,
)
from batocera_gow.host.native_request import exchange
from batocera_gow.host.output_retention import OutputRetention, atomic_record
from batocera_gow.host.renderer_provider_observation import ProviderObservation
from batocera_gow.host.settings import HostSettings
from batocera_gow.host.ssh_config import SSHConfig
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.stock_contract import StockContract
from tests.integration.local.build_executable_fixtures import FIXTURES
from tests.integration.local.test_cleanup_images import (
    ImageStore,
    actual_image,
    image_build,
)
from tests.integration.local.test_image_qualification import checkout_tree
from tests.integration.local.test_native_image_archive import (
    pax_record,
    plain_layer,
    tar_record,
)
from tests.integration.local.test_native_integration import FakeClock, matrix_config
from tests.integration.local.test_native_transfer import Images, Target
from tests.integration.local.test_native_transfer import (
    docker_archive_child as docker_archive_child,  # noqa: PLC0414 - pytest fixture re-export.
)
from tests.integration.local.test_native_transfer import (
    docker_save_child as docker_save_child,  # noqa: PLC0414 - pytest fixture re-export.
)
from tests.integration.local.test_native_transfer import (
    session_inputs as session_inputs,  # noqa: PLC0414 - pytest fixture re-export.
)
from tests.integration.local.test_output_cleanup import attempt, retention

_GIB = 1024**3


@pytest.fixture
def stream_inputs(
    tmp_path: Path,
    docker_archive_child: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[SSHTransport, DockerImages, dict[str, object], Path, Path]]:
    """Supply a genuine metadata-rich saved image and an independently owned home."""
    docker, source, receipt = docker_archive_child
    with tarfile.open(source, "r:") as archive:
        manifest_stream = archive.extractfile("manifest.json")
        assert manifest_stream is not None
        with manifest_stream:
            (manifest,) = json.load(manifest_stream)
        config_stream = archive.extractfile(manifest["Config"])
        assert config_stream is not None
        with config_stream:
            config = json.load(config_stream)
    expected = {
        "Id": "sha256:" + manifest["Config"].removesuffix(".json"),
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": config["rootfs"]["diff_ids"]},
        "Architecture": "amd64",
        "Os": "linux",
    }
    root = tmp_path / "owned"
    root.mkdir()
    state = OwnedState(
        root=root,
        run_id="d" * 32,
        token=uuid.uuid4().hex,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    ssh = tmp_path / "ssh"
    shutil.copyfile(
        Path(__file__).parent / "native_executable_fixtures/ssh_payload.py", ssh
    )
    ssh.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    peer = (FIXTURES / "native_delivery_peer.py").read_text(encoding="utf-8")

    class FixtureSSH(SSHConfig):
        def argv(self) -> list[str]:
            return [sys.executable, str(ssh), *super().argv()[1:]]

    transport = SSHTransport(FixtureSSH("fixture-only"), peer)
    request: dict[str, object] = {
        "action": "image_stream",
        "image": expected["Id"],
        "image_identity": expected,
        "storage_phases": image_load_phases(native_remote.MAX_IMAGE_BYTES, 262144),
        "wolf_container": "must-not-query",
        "api_socket": "must-not-query",
        "host_root": str(root),
        "case_id": state.run_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "pin": pin,
    }
    try:
        yield transport, DockerImages([str(docker)]), request, source, receipt
    finally:
        if state.path.exists():
            state.remove(pin)


def test_ssh_stream_preserves_actual_docker_tar_and_every_terminal_boundary(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """No archive is staged; the real consumer validates original file/link metadata."""
    transport, images, request, source, receipt = stream_inputs
    result = transport.stream_image(images=images, value=request, timeout=5)
    consumed = record(json.loads(receipt.read_bytes()))
    assert result["identity"] == consumed["identity"] == request["image_identity"]
    remote = record(result["pipeline"])
    local = record(result["local_pipeline"])
    assert remote["raw_bytes"] == local["raw_bytes"] == source.stat().st_size
    assert remote["wire_bytes"] == local["wire_bytes"]
    assert remote["load_exit"] == local["save_exit"] == local["ssh_exit"] == 0
    assert remote["stdin_eof"] is True
    assert remote["stdout_eof"] is remote["stderr_eof"] is True
    assert (
        local["save_stdout_eof"]
        is local["ssh_stdout_eof"]
        is local["ssh_stderr_eof"]
        is True
    )
    assert local["cleanup_failures"] == []
    assert not list(source.parent.glob("native-image-*"))


@pytest.mark.parametrize("docker_archive_child", [True], indirect=True)
@pytest.mark.parametrize("stall", ["save", "load"])
def test_owned_stream_distinguishes_save_input_stall_from_load_backpressure(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    stall: str,
) -> None:
    """Force a single slow boundary through the real producer and consumer pipes."""
    transport, images, request, source, receipt = stream_inputs
    delay = (
        "BUILD_FIXTURE_SAVE_START_DELAY"
        if stall == "save"
        else "BUILD_FIXTURE_LOAD_READ_DELAY"
    )
    monkeypatch.setenv(delay, "0.75")
    result = transport.stream_image(images=images, value=request, timeout=5)
    sender, receiver = record(result["local_pipeline"]), record(result["pipeline"])
    source_ns, sink_ns = record(sender["stage_ns"]), record(receiver["stage_ns"])
    timing = record(sender["timing"])
    started_at = number(timing["started_at"])
    first_source_byte = number(timing["first_source_byte_at"])
    assert started_at <= first_source_byte < number(timing["source_eof_at"])
    save_wait = text_number(source_ns["save_read_wait"])
    gated_wait = text_number(source_ns["ssh_write_wait_gated_save"])
    input_wait = text_number(sink_ns["input_wait"])
    load_wait = text_number(sink_ns["load_write_wait"])
    if stall == "save":
        assert first_source_byte - started_at > 0.5
        assert save_wait > gated_wait + 250_000_000
        assert input_wait > load_wait + 250_000_000
    else:
        assert gated_wait > save_wait + 250_000_000
        assert load_wait > input_wait + 250_000_000
        assert number(sender["pending_peak_bytes"]) >= 1024**2
    assert sender["wire_bytes_sent"] == receiver["wire_bytes"]
    assert (
        receiver["load_bytes_written"] == sender["raw_bytes"] == source.stat().st_size
    )
    assert all(number(source_ns[stage]) > 0 for stage in ("parse", "gzip"))
    assert all(number(sink_ns[stage]) > 0 for stage in ("decode", "validate"))
    assert record(json.loads(receipt.read_bytes()))["identity"] == result["identity"]


@pytest.mark.parametrize(
    "failure",
    ["load", "identity", "success-json-with-error-exit", "success-json-without-exit"],
)
def test_pipeline_failure_never_promotes_payload_or_exit_to_success(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    """Original remote load facts and independent local settlement remain distinct."""
    transport, images, request, _, _ = stream_inputs
    if failure == "load":
        monkeypatch.setenv("BUILD_FIXTURE_LOAD_FAILURE", "1")
    elif failure == "identity":
        expected = copy.deepcopy(record(request["image_identity"]))
        expected["Config"] = {"User": "unexpected"}
        request["image_identity"] = expected
    else:
        request["fixture_response"] = (
            "exit-after-json"
            if failure == "success-json-with-error-exit"
            else "no-exit"
        )
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(
            images=images,
            value=request,
            timeout=0.8 if failure == "success-json-without-exit" else 5,
        )
    facts = caught.value.facts
    assert type(facts["save_exit"]) is int
    assert type(facts["ssh_exit"]) is int
    assert facts["cleanup_failures"] == []
    if failure in ("load", "identity"):
        remote = record(facts["remote_failure"])
        assert remote["load_exit"] == (19 if failure == "load" else 0)
        assert "failed" in str(
            record(remote["failure"])["message"]
        ) or "mismatch" in str(record(remote["failure"])["message"])
        if failure == "load":
            assert (
                base64.b64decode(str(remote["stderr"]))
                == b"original-private-load-failure\n"
            )
    elif failure == "success-json-with-error-exit":
        assert facts["ssh_exit"] == 23
    else:
        original = record(facts["failure"])
        assert original["class"] in ("NativeError", "TimeoutExpired")
        assert facts["save_exit"] == 0
        assert facts["ssh_exit"] != 0
        assert facts["ssh_stdout_eof"] is facts["ssh_stderr_eof"] is True
        assert facts["save_descendants_settled"] is True
        assert facts["ssh_descendants_settled"] is True
        response = record(json.loads(base64.b64decode(str(facts["ssh_stdout"]))))
        assert response["ok"] is True


def test_completed_save_is_not_charged_for_receiver_response_delay(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A settled save keeps its own deadline while SSH response uses the whole bound."""
    transport, images, request, source, receipt = stream_inputs
    monkeypatch.setattr(native_delivery, "_SAVE_LOAD_SECONDS", 0.5)
    monkeypatch.setenv("BUILD_FIXTURE_SAVE_EXIT_DELAY", "0.08")
    request["fixture_response_delay"] = 0.6
    result = transport.stream_image(images=images, value=request, timeout=3)
    local = record(result["local_pipeline"])
    remote = record(result["pipeline"])
    timing = record(local["timing"])
    assert number(timing["source_eof_at"]) < number(timing["save_completed_at"])
    assert number(timing["save_completed_at"]) < number(timing["save_deadline"])
    assert number(timing["input_closed_at"]) < number(timing["save_deadline"])
    assert time.monotonic() > number(timing["save_deadline"])
    assert local["save_completed"] is True
    assert local["save_exit"] == local["ssh_exit"] == remote["load_exit"] == 0
    assert local["save_stdout_eof"] is local["save_stderr_eof"] is True
    assert local["ssh_stdout_eof"] is local["ssh_stderr_eof"] is True
    assert remote["stdin_eof"] is remote["stdout_eof"] is remote["stderr_eof"] is True
    assert remote["raw_bytes"] == local["raw_bytes"] == source.stat().st_size
    assert remote["wire_bytes"] == local["wire_bytes_sent"] == local["wire_bytes"]
    assert json.loads(receipt.read_bytes())["identity"] == request["image_identity"]


def test_save_deadline_still_rejects_early_eof_without_timely_owned_exit(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """EOF and complete bytes do not waive the pending save's settled-exit bound."""
    transport, images, request, _, receipt = stream_inputs
    monkeypatch.setattr(native_delivery, "_SAVE_LOAD_SECONDS", 0.4)
    monkeypatch.setenv("BUILD_FIXTURE_SAVE_EXIT_DELAY", "0.8")
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=3)
    facts = caught.value.facts
    timing = record(facts["timing"])
    assert facts["save_stdout_eof"] is facts["save_stderr_eof"] is True
    assert facts.get("save_completed") is not True
    assert number(timing["source_eof_at"]) < number(timing["save_deadline"])
    assert number(timing["failure_at"]) >= number(timing["save_deadline"])
    assert "deadline" in str(record(facts["failure"])["message"])
    assert facts["save_descendants_settled"] is True
    assert facts["ssh_descendants_settled"] is True
    assert facts["cleanup_failures"] == []
    assert not receipt.exists()


def test_remote_image_deadline_retains_interrupted_stack_and_original_pipe_facts(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real helper's typed delivery error must not discard its SIGALRM frames."""
    _, _, request, source, receipt = stream_inputs
    monkeypatch.setenv("BUILD_FIXTURE_NATIVE_MAIN", "1")
    monkeypatch.setenv("BUILD_FIXTURE_LOAD_DELAY", "0.8")
    request["timeout"] = 0.4
    header = json.dumps(request).encode()
    body = zlib.compress(source.read_bytes(), wbits=31)
    exchanged = exchange(
        command=[sys.executable, str(FIXTURES / "native_delivery_peer.py")],
        payload=b"GOWIMG1\n" + len(header).to_bytes(4, "big") + header + body,
        timeout=3,
    )
    response = record(json.loads(exchanged.stdout))
    assert response["ok"] is False
    failure = record(response["delivery_failure"])
    assert record(failure["failure"])["message"] == "Native operation deadline expired"
    deadline = record(failure["deadline"])
    frames = [
        record(frame) for frame in native_remote.sequence(deadline["interrupted_stack"])
    ]
    assert any(frame["function"] == "_pump" for frame in frames)
    assert 1 <= len(frames) <= 8
    assert all(set(frame) == {"file", "function", "line"} for frame in frames)
    assert failure["raw_bytes"] == source.stat().st_size
    assert failure["wire_bytes"] == len(body)
    assert failure["stdin_eof"] is True
    assert failure["stdout_eof"] is failure["stderr_eof"] is False
    assert failure["terminal_phase"] == "settlement_wait"
    assert number(record(failure["stage_ns"])["settlement_wait"]) > 0
    assert failure["load_descendants_settled"] is True
    assert exchanged.facts["returncode"] == 1
    assert exchanged.facts["stdout_eof"] is exchanged.facts["stderr_eof"] is True
    assert exchanged.facts["settled"] is True
    assert not receipt.exists()


@pytest.mark.parametrize(
    "mode", ["failure", "closed-timeout", "raw-over", "encoded-over"]
)
def test_save_failure_caps_and_eof_without_exit_settle_owned_producer(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    docker_save_child: list[str],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """A compressible or noisy producer cannot evade stream caps or remain alive."""
    transport, _, request, _, _ = stream_inputs
    if mode in ("raw-over", "encoded-over"):
        monkeypatch.setattr(native_delivery, "MAX_IMAGE_BYTES", 4096)
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(
            images=DockerImages([*docker_save_child, mode]),
            value=request,
            timeout=0.8 if mode == "closed-timeout" else 5,
        )
    facts = caught.value.facts
    assert facts["cleanup_failures"] == []
    assert type(facts["save_exit"]) is int
    if mode == "failure":
        assert facts["save_exit"] == 17
        assert (
            base64.b64decode(str(facts["save_stderr"]))
            == b"synthetic-private-diagnostic\n"
        )
    elif mode == "closed-timeout":
        assert "deadline" in str(record(facts["failure"])["message"])
    elif mode == "raw-over":
        assert "bounded raw archive size" in str(record(facts["failure"])["message"])
    else:
        assert "uncompressed TAR" in str(record(facts["failure"])["message"])
    pid = int(
        Path(docker_save_child[1]).with_suffix(".pid").read_text(encoding="utf-8")
    )
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


class DeviceFreeTarget(Target):
    """Refuse any Wolf operation, including discovery during finalization."""

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Refuse session effects even during finalization of image-only state."""
        assert value["action"] not in ("preflight", "snapshot", "remove_state")
        return super().request(value, timeout)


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
            coordinator.make_case("frontend")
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


@pytest.mark.parametrize("fault", ["bytes", "inodes", "quota", "unknown"])
def test_consuming_capacity_refuses_before_any_owned_allocation(
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    tmp_path: Path,
    fault: str,
) -> None:
    """Wire allowance or unrelated home free space cannot supply Docker capacity."""
    observation = storage_observation(tmp_path)
    observation.update(available_bytes=20 * _GIB, available_inodes=1000000)
    if fault == "bytes":
        observation["available_bytes"] = _GIB
    elif fault == "inodes":
        observation["available_inodes"] = 4096
    elif fault == "quota":
        observation["quota"] = "unknown"
    else:
        observation.pop("available_bytes")

    class CapacityTarget(Target):
        def request(
            self, value: dict[str, object], timeout: float
        ) -> dict[str, object]:
            if value["action"] == "image_capacity":
                admit_storage(
                    {"docker": observation},
                    {"load": {"docker": {"bytes": 2 * _GIB, "inodes": 1}}},
                )
            return super().request(value, timeout)

    snapshot, config, images, artifacts = session_inputs
    target = CapacityTarget()
    try:
        with (
            pytest.raises(NativeError),
            NativeSession(
                snapshot=snapshot,
                config=config,
                transport=target,
                images=images,
                artifacts=artifacts,
            ),
        ):
            pytest.fail("Unadmitted storage must not allocate")
        assert target.states == {"foreign-state": "foreign-owner"}
        assert "image_allocate" not in target.actions
        assert target.loads == 0
    finally:
        artifacts.close()


def test_phase_peaks_group_actual_filesystems_without_summing_serial_phases(
    tmp_path: Path,
) -> None:
    """An archive coexisting with unpacked bytes shares the real backing allowance."""
    first = storage_observation(tmp_path)
    first.update(available_bytes=10 * _GIB, available_inodes=1000000)
    alias = dict(first)
    allocations = {
        "archive": {"bytes": 4 * _GIB, "inodes": 1},
        "image-store": {"bytes": 4 * _GIB, "inodes": 1},
    }
    with pytest.raises(NativeError, match="Insufficient"):
        admit_storage(
            {"archive": first, "image-store": alias}, {"load-with-archive": allocations}
        )
    device = alias["device"]
    assert type(device) is int
    distinct = {**alias, "device": device + 1}
    admitted = admit_storage(
        {"archive": first, "image-store": distinct}, {"load-with-archive": allocations}
    )
    assert record(admitted["load-with-archive"])["filesystems"] == 2
    serial = admit_storage(
        {"archive": first, "image-store": alias},
        {
            "export": {"archive": allocations["archive"]},
            "load": {"image-store": allocations["image-store"]},
        },
    )
    assert set(serial) == {"export", "load"}


def test_real_tmpfs_capacity_also_requires_available_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bounded writable tmpfs with free bytes does not establish memory allowance."""
    with tempfile.TemporaryDirectory(
        prefix="gow-capacity-", dir="/dev/shm"
    ) as directory:
        observed = storage_observation(Path(directory))
        assert observed["filesystem"] == "tmpfs"
        monkeypatch.setattr(native_remote, "available_memory", lambda: 0)
        with pytest.raises(NativeError, match="memory"):
            admit_storage(
                {"logs": observed}, {"collect": {"logs": {"bytes": 4096, "inodes": 1}}}
            )


def test_inaccessible_consuming_storage_is_not_an_available_filesystem(
    tmp_path: Path,
) -> None:
    """Missing actual storage refuses instead of inheriting its parent's space."""
    with pytest.raises(FileNotFoundError):
        storage_observation(tmp_path / "missing-store")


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


class DockerOnlyOperations(Operations):
    """Permit only independently supplied Docker observations, never Wolf APIs."""

    def _docker_daemon(self, info: object) -> tuple[Path, int]:
        """Supply only the external Docker authority for this filesystem fixture."""
        assert record(info)["OSType"] == "linux"
        return Path("/proc/self"), os.getgid()

    def docker(self, *args: str) -> str:
        """Provide only the Linux daemon and empty-consumer observations."""
        if args == ("info", "--format", "{{json .}}"):
            return json.dumps(
                {"OSType": "linux", "SecurityOptions": [], "ID": "fixture-daemon"}
            )
        if args == ("ps", "-aq", "--no-trunc"):
            return ""
        raise AssertionError(args)


def test_real_device_free_allocation_cleanup_preserves_protected_userdata(
    tmp_path: Path,
) -> None:
    """No session health/schema is needed to allocate and settle owned state."""
    protected = tmp_path / "profile-data"
    protected.mkdir()
    (protected / "save").write_bytes(b"preserve")
    request: dict[str, object] = {
        "action": "image_preflight",
        "timeout": 5,
        "host_root": str(tmp_path),
        "wolf_container": "must-not-query",
        "api_socket": "must-not-query",
        "protected": [str(protected)],
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "case_id": "a" * 32,
        "token": "owner",
    }
    preflight = DockerOnlyOperations(request).dispatch()
    request.update(action="image_allocate", root_pin=preflight["root_pin"])
    pin = DockerOnlyOperations(request).dispatch()["pin"]
    request.update(action="image_remove_state", pin=pin)
    assert DockerOnlyOperations(request).dispatch() == {"removed": True}
    assert (protected / "save").read_bytes() == b"preserve"
    assert list((tmp_path / "test-runs").iterdir()) == []


def test_image_scratch_removal_cannot_race_receiver_entry(tmp_path: Path) -> None:
    """An actual opening receiver lock protects the still-unmarked owned scratch."""
    request: dict[str, object] = {
        "action": "image_allocate",
        "timeout": 5,
        "host_root": str(tmp_path),
        "root_pin": native_remote.identity(tmp_path.stat()),
        "uid": os.getuid() or 1000,
        "gid": os.getgid() or 1000,
        "case_id": "a" * 32 + "-image-transfer",
        "token": "owner",
    }
    pin = DockerOnlyOperations(request).dispatch()["pin"]
    request.update(action="image_remove_state", pin=pin)
    state = tmp_path / "test-runs" / str(request["case_id"])
    descriptor = os.open(state, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            DockerOnlyOperations(request).dispatch()
        assert state.is_dir()
    finally:
        os.close(descriptor)
    assert DockerOnlyOperations(request).dispatch() == {"removed": True}
    assert not state.exists()


@pytest.mark.parametrize(
    ("short_role", "image_store_pressure"),
    [("docker", True), ("image_store", True), ("docker_tmp", False)],
)
def test_remote_capacity_attributes_pressure_to_actual_image_filesystems(
    tmp_path: Path, short_role: str, *, image_store_pressure: bool
) -> None:
    """The real capacity reducer distinguishes an independent Docker tmp device."""
    base = storage_observation(tmp_path)
    roles = ("docker", "image_store", "docker_tmp")

    class StoreCapacity(DockerOnlyOperations):
        def _daemon_storage(self, info: object, daemon: Path) -> dict[str, object]:
            assert record(info)["ID"] == "fixture-daemon"
            assert daemon == Path("/proc/self")
            return {
                role: {
                    **base,
                    "device": index,
                    "available_bytes": 1 if role == short_role else 32 * _GIB,
                }
                for index, role in enumerate(roles)
            }

    request: dict[str, object] = {
        "action": "image_capacity",
        "timeout": 4.0,
        "storage_phases": {
            "image-load": {role: {"bytes": 8192, "inodes": 1} for role in roles}
        },
    }
    with pytest.raises(StorageAdmissionError) as refusal:
        StoreCapacity(request).dispatch()
    assert refusal.value.facts["reason"] == "bytes-insufficient"
    assert refusal.value.facts["image_store_pressure"] is image_store_pressure


def test_early_success_receiver_cannot_accept_unconsumed_input(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """Even a complete-looking zero exit needs matching consumed bytes and EOF."""
    transport, images, request, _, receipt = stream_inputs
    request["fixture_response"] = "early-success"
    with pytest.raises(ImageDeliveryError):
        transport.stream_image(images=images, value=request, timeout=5)
    assert not receipt.exists()


@pytest.mark.parametrize("role", ["save", "ssh", "load"])
def test_pipeline_settles_escaped_adopted_descendants_at_each_process_boundary(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
) -> None:
    """An escaped child holding stream FDs cannot survive a successful transfer."""
    transport, images, request, _, _ = stream_inputs
    marker = tmp_path / "escaped-lifetime.json"
    producer = [*images.command, "image", "save", str(request["image"])]
    receiver = [*transport.config.argv(), transport.remote_command]
    wrapper = [sys.executable, str(FIXTURES / "descendant_command.py"), str(marker)]
    if role == "save":
        producer = [*wrapper, *producer]
    elif role == "ssh":
        receiver = [*wrapper, *receiver]
    else:
        monkeypatch.setenv("BUILD_FIXTURE_ESCAPE_LOAD", str(marker))
        monkeypatch.setenv(
            "BUILD_FIXTURE_ESCAPE_HELPER", str(FIXTURES / "escaped_stream_child.py")
        )
    result = deliver_image(
        producer=producer,
        receiver=receiver,
        request=request,
        timeout=7,
        control_prefix=transport.control_prefix(),
    )
    lifetime = record(json.loads(marker.read_bytes()))
    try:
        fields = (
            (Path("/proc") / str(lifetime["pid"]) / "stat")
            .read_text(encoding="ascii")
            .rsplit(") ", 1)[1]
            .split()
        )
    except FileNotFoundError:
        pass
    else:
        assert int(fields[19]) != lifetime["start"]
    local = record(result["local_pipeline"])
    assert local["save_descendants_settled"] is local["ssh_descendants_settled"] is True
    assert record(result["pipeline"])["load_descendants_settled"] is True
    assert local["wire_bytes_sent"] == record(result["pipeline"])["wire_bytes"]


def test_checked_native_payload_keeps_standalone_read_only_protocol(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """The full checked helper executes through real argv/stdin, not a source stub."""
    original, _, _, _, _ = stream_inputs
    transport = SSHTransport(
        original.config,
        files("batocera_gow.host")
        .joinpath("native_remote.py")
        .read_text(encoding="utf-8"),
    )
    result = transport.request(
        {
            "action": "image_snapshot",
            "wolf_container": "unused",
            "api_socket": "unused",
            "timeout": 5,
        },
        5,
    )
    assert result == {"containers": [], "lobbies": []}


def test_local_capacity_queries_use_the_supplied_execution_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ambient Docker settings cannot override an invocation's selected context."""
    monkeypatch.setenv("DOCKER_HOST", "tcp://ambient.invalid:2375")
    environment = {**os.environ, "DOCKER_HOST": "tcp://selected.invalid:2375"}
    with pytest.raises(NativeError, match="mapped-writer"):
        local_storage_admission(
            command=[sys.executable, str(FIXTURES / "native_storage_docker.py")],
            state_root=tmp_path,
            phases={"tiny-state": {"state": {"bytes": 4096, "inodes": 1}}},
            environment=environment,
            cwd=tmp_path,
        )
    observed = record(json.loads((tmp_path / "storage-query.json").read_bytes()))
    assert observed == {
        "cwd": str(tmp_path),
        "docker_host": "tcp://selected.invalid:2375",
    }
    assert (
        record(local_evidence_admission(tmp_path)["observation"])["device"]
        == tmp_path.stat().st_dev
    )


class PressureTarget(DeviceFreeTarget):
    """Use recorded storage observations and the maintained image cleanup protocol."""

    def __init__(self, images: LocalImages, store: ImageStore, outcome: str) -> None:
        """Borrow the image protocol and independent capacity observation."""
        super().__init__(present=False, images=images)
        self.store = store
        self.outcome = outcome
        self.capacities: list[int] = []
        self.observations = 0

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Keep upload authority and the reference observation independently pinned."""
        action = value["action"]
        binding = self.store.binding
        if action == "image_preflight":
            return {
                "root_pin": binding["root_pin"],
                "docker_id": binding["docker_id"],
                "retention_target_identity": binding["machine"],
            }
        if action == "image_capacity":
            return self.measured_capacity()
        if action in ("image_cleanup_observe", "image_cleanup_remove"):
            assert value["cleanup_authorized"] is True
            assert value["cleanup_authorized_root"] == binding["host_root"]
            if action == "image_cleanup_observe":
                observed = self.store.observe()
                self.observations += 1
                if self.observations > 1:
                    changes: dict[str, dict[str, object]] = {
                        "changed-daemon": {"docker_id": "replaced"},
                        "changed-machine": {"machine": {"boot_id": "replaced"}},
                        "changed-root": {"root_pin": [1, 9, 3, 4, 5]},
                    }
                    observed["target_binding"] = {
                        **record(observed["target_binding"]),
                        **changes.get(self.outcome, {}),
                    }
                return observed
            assert value["cleanup_target_binding"] == binding
            return self.store.remove(record(value["expected_image"]))
        return super().request(value, timeout)

    def measured_capacity(self) -> dict[str, object]:
        """Measure independent headroom; removing a large image guarantees nothing."""
        reclaims = "sha256:" + "c" * 64 not in self.store.images
        available = (
            2
            if self.outcome == "abundant" or (reclaims and self.outcome == "fits")
            else 1
        )
        self.capacities.append(available)
        if available == 1:
            message = "bounded fixture bytes"
            raise StorageAdmissionError(
                message,
                {
                    "operation": "storage-admission",
                    "reason": "bytes-insufficient",
                    "image_store_pressure": self.outcome != "unrelated",
                },
            )
        return {"available_bytes": available}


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

    monkeypatch.setattr(native_preparation, "DockerImages", ProvidedImages)
    monkeypatch.setattr(native_preparation, "SSHTransport", ProvidedTransport)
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
    with native_preparation.open_native_session(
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


class LocalPreflightTarget(DeviceFreeTarget):
    """Model only the disposable root, residency and capacity protocol."""

    target_kind = "local"
    target = "local"
    target_identity = native_local.local_target_identity()

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Refuse storage before a case starts, with an independent root receipt."""
        action = value["action"]
        if action == "image_local_root_create":
            return {
                "local_namespace": {
                    **record(value["local_namespace"]),
                    "pin": {"directory": [1, 2, 3, 4, 5]},
                },
                "effective_identity": {"uid": 0, "gid": 0},
            }
        if action == "image_local_root_remove":
            return {
                "removed": True,
                "non_use_verified": True,
                "local_namespace": value["local_namespace"],
            }
        if action == "image_capacity":
            message = "Fixture capacity refuses before any case allocation"
            raise NativeError(message)
        return super().request(value, timeout)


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
    monkeypatch.setattr(native_integration, "DockerImages", ProvidedImages)
    monkeypatch.setattr(native_preparation, "DockerImages", ProvidedImages)
    monkeypatch.setattr(native_preparation, "SSHTransport", ProvidedTransport)
    monkeypatch.setattr(native_local, "LocalTransport", lambda _payload: local)
    monkeypatch.chdir(tmp_path)
    namespace = "/tmp/gow-native-" + uuid.uuid4().hex  # noqa: S108 - a route only, never allocated by this fixture.
    with socket.socket(socket.AF_UNIX) as endpoint:
        endpoint.bind("docker-fixture.sock")
    monkeypatch.setenv("DOCKER_HOST", "unix://" + str(tmp_path / "docker-fixture.sock"))
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    if command == "list":
        assert native_integration.main(["list", selector]) == 0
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
        assert native_integration.main([*options, *common]) == status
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


@pytest.mark.parametrize(
    ("limit", "message"), [(128, "wire byte limit"), (2048, "raw byte limit")]
)
def test_remote_load_independently_bounds_wire_and_decompressed_bytes(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    limit: int,
    message: str,
) -> None:
    """A gzip stream admitted by the sender still meets the receiver's own bound."""
    transport, images, request, _, _ = stream_inputs
    request["fixture_byte_limit"] = limit
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    remote = record(caught.value.facts["remote_failure"])
    assert message in str(record(remote["failure"])["message"])
    assert remote["load_descendants_settled"] is True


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

    monkeypatch.setattr(native_preparation, "time", clock)
    monkeypatch.setattr(native_preparation, "SystemClock", lambda: clock)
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


@pytest.mark.parametrize(
    "damage",
    ["none", "missing", "contradictory", "unreadable", "unreadable-receiver"],
)
def test_real_stream_settlement_receipts_govern_owned_helper_cleanup(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    damage: str,
) -> None:
    """The actual helper removes settled state and retains unknown or false closure."""
    transport, images, request, _, _ = stream_inputs
    transport.stream_image(images=images, value=request, timeout=5)
    home = Path(str(request["host_root"])) / "test-runs" / str(request["case_id"])
    settled = home / ".native-control/image-stream-settled.json"
    if damage == "missing":
        settled.unlink()
    elif damage in ("contradictory", "unreadable-receiver"):
        receipt = record(json.loads(settled.read_bytes()))
        if damage == "contradictory":
            receipt["settled"] = False
        else:
            receipt["receiver"] = None
        settled.write_text(json.dumps(receipt), encoding="utf-8")
    elif damage == "unreadable":
        settled.write_text("{", encoding="utf-8")
    helper = SSHTransport(
        transport.config,
        files("batocera_gow.host")
        .joinpath("native_remote.py")
        .read_text(encoding="utf-8"),
    )
    cleanup = {**request, "action": "image_remove_state", "timeout": 5}
    observe = {**cleanup, "receipt_only": True}
    if damage == "none":
        with pytest.raises(NativeError):
            helper.request({**cleanup, "receipt_only": False}, 5)
        assert home.is_dir()
        assert helper.request(cleanup, 5) == {"removed": True}
        assert not home.exists()
    elif damage == "unreadable-receiver":
        with pytest.raises(NativeError):
            helper.request(observe, 5)
        assert helper.request(cleanup, 5) == {"removed": True}
        assert not home.exists()
    elif damage == "contradictory":
        # Unresolved closure remains readable evidence, never cleanup proof.
        receipt = helper.request(observe, 5)
        assert receipt["settled"] is False
        assert record(receipt["receiver"])["load_exit"] == 0
        with pytest.raises(NativeError, match="image-load-settlement-unresolved"):
            helper.request(cleanup, 5)
        assert home.is_dir()
    else:
        with pytest.raises(NativeError):
            helper.request(observe, 5)
        code = "image-load-settlement-unknown" if damage == "missing" else None
        with pytest.raises(NativeError, match=code):
            helper.request(cleanup, 5)
        assert home.is_dir()


@pytest.mark.parametrize("late_entry", [False, True])
def test_guarded_cleanup_requires_receiver_still_has_not_entered(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    *,
    late_entry: bool,
) -> None:
    """A late receiver may settle after inspection and before guarded removal."""
    transport, images, request, source, _ = stream_inputs
    helper = SSHTransport(
        transport.config,
        files("batocera_gow.host")
        .joinpath("native_remote.py")
        .read_text(encoding="utf-8"),
    )
    cleanup = {**request, "action": "image_remove_state", "timeout": 5}
    observe = {**cleanup, "receipt_only": True}
    assert helper.request(observe, 5) == {"entered": False}
    guarded = {**cleanup, "require_unentered": True}
    if late_entry:
        transport.stream_image(images=images, value=request, timeout=5)
        with pytest.raises(NativeError):
            helper.request(guarded, 5)
        receipt = helper.request(observe, 5)
        assert receipt["settled"] is True
        assert record(receipt["receiver"])["raw_bytes"] == source.stat().st_size
    else:
        assert helper.request(guarded, 5) == {"removed": True}
        home = Path(str(request["host_root"])) / "test-runs" / str(request["case_id"])
        assert not home.exists()


class ProcessTarget:
    """Use real owned state and pipes with fixture-only residency and capacity."""

    def __init__(
        self,
        *,
        transport: SSHTransport,
        host_root: str,
        source: Path,
        mode: str,
        context_path: Path,
    ) -> None:
        """Borrow the protocol process transport and actual owned root."""
        self.transport: SSHTransport = transport
        self.host_root: str = host_root
        self.source = source
        self.mode = mode
        self.context_path = context_path
        self.target_kind = transport.target_kind
        self.target = transport.target
        self.target_identity = transport.target_identity
        self.stream_attempts = 0
        self.receipt_attempts = 0
        self.transfer_cleanup_attempts = 0

    def request(self, value: dict[str, object], timeout: float) -> dict[str, object]:
        """Dispatch real allocation/cleanup after controlled admission observations."""
        assert timeout > 0
        action = value["action"]
        if action == "image_preflight":
            return {"root_pin": native_remote.identity(Path(self.host_root).stat())}
        if action == "image_status":
            return {"present": False}
        if action == "image_capacity":
            return local_evidence_admission(Path(self.host_root))
        assert action in ("image_allocate", "image_remove_state")
        if action == "image_remove_state" and str(value["case_id"]).endswith(
            "-image-transfer"
        ):
            if value.get("receipt_only") is True:
                self.receipt_attempts += 1
                return self.transport.request(value, timeout)
            self.transfer_cleanup_attempts += 1
            if self.mode in ("pass", "failure", "lost-pass", "lost-failure"):
                self._assert_durable_receipt(value)
        return Operations(value).dispatch()

    def _assert_durable_receipt(self, request: dict[str, object]) -> None:
        context = record(json.loads(self.context_path.read_bytes()))
        checkpoint = context.get("image_transfer_receiver_receipt")
        if self.mode.startswith("lost"):
            assert self.context_path.stat().st_mode & 0o777 == 0o600
            retained = record(checkpoint)
            assert retained["case_id"] == request["case_id"]
            assert retained["pin"] == request["pin"]
            receiver = record(record(retained["receipt"])["receiver"])
            assert receiver["raw_bytes"] == self.source.stat().st_size
        else:
            assert checkpoint is None

    def stream_image(
        self, images: LocalImages, value: dict[str, object], timeout: float
    ) -> dict[str, object]:
        """Deliver actual source bytes through the maintained stream interface."""
        self.stream_attempts += 1
        return self.transport.stream_image(images=images, value=value, timeout=timeout)


def bind_fixture_producer(
    *, snapshot: BuildSnapshot, expected: dict[str, object], source: Path
) -> BuildSnapshot:
    """Select the tiny saved image and bind its actual compact producer evidence."""
    snapshot = BuildSnapshot(
        root=snapshot.root,
        runtime=snapshot.runtime,
        image=str(expected["Id"]),
        build_id=snapshot.build_id,
    )
    layers = sequence(record(expected["RootFS"])["Layers"])
    with tarfile.open(source, "r:") as archive:
        physical_bytes = archive.getmember("layer/layer.tar").size
    producer = {
        "image_id": snapshot.image,
        "build_id": snapshot.build_id,
        "base": {
            "layers": layers,
            "physical_layers": [{"bytes": physical_bytes}],
        },
        "preservation": {
            "result": {
                "layers": layers,
                "archive_metadata": {
                    "schema": 1,
                    "path_grammar": "canonical-posix-4096-128-v1",
                    "image": snapshot.image,
                    "build_id": snapshot.build_id,
                    "diff_ids": [],
                    "layers": [],
                },
            }
        },
    }
    evidence = snapshot.runtime.parent
    (evidence / "build-manifest.json").write_text(
        json.dumps(producer), encoding="utf-8"
    )
    (evidence / "stock-manifest.json").write_text(
        json.dumps(
            {
                "entries": {
                    "/": {"type": stat.S_IFDIR},
                    "/usr/bin/fixture": {"type": stat.S_IFREG},
                    "/fixture-link": {"type": stat.S_IFLNK},
                }
            }
        ),
        encoding="utf-8",
    )
    return snapshot


def assert_lost_receiver_receipt(
    *,
    sender: dict[str, object],
    retained: dict[str, object],
    success: bool,
    raw_bytes: int,
) -> dict[str, object]:
    """Check recovered evidence separately from the failed foreground exchange."""
    assert sender["ssh_exit"] == 255
    assert sender["ssh_stdout"] == ""
    assert "remote_failure" not in sender
    assert record(sender["failure"])["class"] == "JSONDecodeError"
    recovered = record(retained["receiver_receipt"])
    assert recovered["settled"] is True
    assert retained["cleanup_complete"] is True
    receiver = record(recovered["receiver"])
    assert receiver["raw_bytes"] == receiver["load_bytes_written"] == raw_bytes
    assert receiver["wire_bytes"] == sender["wire_bytes_sent"]
    assert (
        receiver["stdin_eof"]
        is receiver["stdout_eof"]
        is receiver["stderr_eof"]
        is True
    )
    assert receiver["load_descendants_settled"] is True
    assert receiver["load_exit"] == (0 if success else 19)
    assert receiver["terminal_phase"] == ("verify_identity" if success else "load_exit")
    if success:
        assert "failure" not in receiver
    else:
        assert record(receiver["failure"])["message"] == "Bounded image load failed"
    return receiver


def assert_private_transfer_report(
    *, artifacts: Artifacts, source: Path, marker: str, failure: bool, lost: bool
) -> None:
    """Check that private diagnostics do not reach the shareable report."""
    public_bytes = (artifacts.path / "session-report.json").read_bytes()
    private_path = artifacts.path / "image-preparation-private.json"
    private_bytes = private_path.read_bytes()
    private = record(json.loads(private_bytes))
    public = record(record(json.loads(public_bytes))["preparation"])
    assert str(source.parent).encode() not in public_bytes
    assert marker.encode() not in public_bytes
    assert base64.b64encode(marker.encode()) not in public_bytes
    assert str(source.parent).encode() in private_bytes
    assert private_path.stat().st_mode & 0o777 == 0o600
    assert artifacts.path.stat().st_mode & 0o777 == 0o700
    if failure or lost:
        local = record(record(private["original_failure"])["facts"])
        remote = (
            assert_lost_receiver_receipt(
                sender=local,
                retained=record(private["transfer"]),
                success=not failure,
                raw_bytes=source.stat().st_size,
            )
            if lost
            else record(local["remote_failure"])
        )
        assert record(public["original_failure"])["class"] == "ImageDeliveryError"
        assert public["status"] == "failed"
    else:
        pipeline = record(private["pipeline"])
        local, remote = record(pipeline["local_pipeline"]), record(pipeline["pipeline"])
        assert public["status"] == "passed"
        assert record(record(public["pipeline"])["local"])["raw_bytes"] == (
            source.stat().st_size
        )
    assert base64.b64decode(str(local["save_stderr"])).decode() == marker
    assert marker in base64.b64decode(str(remote["stderr"])).decode()
    assert b"stage_ns" not in public_bytes
    assert b"receiver_receipt" not in public_bytes
    assert public["private_evidence"] == "image-preparation-private.json"


@pytest.mark.parametrize(
    "mode",
    [
        "pass",
        "failure",
        "lost-pass",
        "lost-failure",
        "lost-receipt",
        "lost-unpublished",
    ],
)
def test_real_transfer_retains_private_originals_without_public_envelope_leaks(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    session_inputs: tuple[BuildSnapshot, NativeConfig, LocalImages, Artifacts],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """Real child stderr and storage paths survive privately through final reduction."""
    failure, lost = mode.endswith("failure"), mode.startswith("lost")
    receipt_failure = {
        "lost-receipt": "RequestError",
        "lost-unpublished": "OSError",
    }.get(mode)
    transport, source_images, request, source, consumed = stream_inputs
    original_snapshot, original_config, _, artifacts = session_inputs
    expected = record(request["image_identity"])
    selected = bind_fixture_producer(
        snapshot=original_snapshot, expected=expected, source=source
    )
    config = replace(
        original_config,
        image=selected.image,
        target=transport.target,
        host_root=str(request["host_root"]),
        roots=None,
        render_node=None,
        video_caps=None,
        local_root=None,
        wolf_container=None,
        api_socket=None,
        profile=None,
        selectors=(),
        session_required=False,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    marker = "private-stream-fixture:" + str(source.parent) + "/licensed-input\n"
    monkeypatch.setenv("BUILD_FIXTURE_SAVE_STDERR", marker)
    monkeypatch.setenv("BUILD_FIXTURE_LOAD_STDERR", marker)
    if failure:
        monkeypatch.setenv("BUILD_FIXTURE_LOAD_FAILURE", "1")
    if lost:
        monkeypatch.setenv("BUILD_FIXTURE_LOSE_LOAD_RESPONSE", "1")
    if mode == "lost-unpublished":
        fail_first_receipt_publication(artifacts, monkeypatch)
    if mode == "lost-receipt":
        monkeypatch.setenv("BUILD_FIXTURE_LOSE_RECEIPT_RESPONSE", "1")

    class SelectedImages(DockerImages):
        def inspect(self, image: str) -> dict[str, object]:
            assert image == expected["Id"]
            return copy.deepcopy(expected)

    def fixture_export(
        command: object, path: Path, *, byte_limit: int
    ) -> dict[str, object]:
        assert (command, byte_limit) == (
            tuple(source_images.command),
            config.image_byte_limit,
        )
        return local_evidence_admission(path)

    monkeypatch.setattr(native_preparation, "local_export_admission", fixture_export)

    target = ProcessTarget(
        transport=transport,
        host_root=config.host_root,
        source=source,
        mode=mode,
        context_path=artifacts.path / "run-context.json",
    )
    session = NativeSession(
        snapshot=selected,
        config=config,
        transport=target,
        images=SelectedImages(list(source_images.command)),
        artifacts=artifacts,
    )
    try:
        outcome = (
            pytest.raises(ImageDeliveryError) if failure or lost else nullcontext()
        )
        with outcome as caught, session:
            assert session.prepared is True
        assert target.stream_attempts == 1
        assert target.receipt_attempts == int(lost)
        assert target.transfer_cleanup_attempts == int(receipt_failure is None)
        if receipt_failure is not None:
            assert caught is not None
            assert_failed_receipt_retains_transfer(
                artifacts=artifacts,
                host_root=Path(config.host_root),
                source=source,
                original=caught.value,
                receipt_failure=receipt_failure,
            )
            assert consumed.exists()
            return
        assert_private_transfer_report(
            artifacts=artifacts,
            source=source,
            marker=marker,
            failure=failure,
            lost=lost,
        )
        assert consumed.exists() is not failure
    finally:
        artifacts.close()


def fail_first_receipt_publication(
    artifacts: Artifacts, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse the first receipt-bearing write at the local filesystem boundary."""
    original_replace = artifacts.replace
    failed = False

    def full_destination(name: str, data: bytes) -> None:
        nonlocal failed
        if (
            not failed
            and name == "run-context.json"
            and "image_transfer_receiver_receipt" in record(json.loads(data))
        ):
            failed = True
            raise OSError(errno.ENOSPC, "Private receipt fixture")
        original_replace(name, data)

    monkeypatch.setattr(artifacts, "replace", full_destination)


def assert_failed_receipt_retains_transfer(
    *,
    artifacts: Artifacts,
    host_root: Path,
    source: Path,
    original: ImageDeliveryError,
    receipt_failure: str,
) -> None:
    """Unknown or unpersisted receiver facts preserve the original checkpoint."""
    context = record(json.loads((artifacts.path / "run-context.json").read_bytes()))
    owners = record(context["owned_requests"])
    transfer = record(owners["image-transfer"])
    reservation = record(owners["image-reservation"])
    assert (host_root / "test-runs" / str(reservation["case_id"])).is_dir()
    checkpoint = (
        host_root
        / "test-runs"
        / str(transfer["case_id"])
        / ".native-control/image-stream-settled.json"
    )
    receipt = record(json.loads(checkpoint.read_bytes()))
    assert receipt["settled"] is True
    assert record(receipt["receiver"])["raw_bytes"] == source.stat().st_size
    private = record(
        json.loads((artifacts.path / "image-preparation-private.json").read_bytes())
    )
    failed = record(private["original_failure"])
    assert failed["message"] == str(original)
    assert failed["facts"] == original.facts
    assert original.facts["ssh_exit"] == 255
    transfer_report = record(private["transfer"])
    failure = record(transfer_report["receiver_receipt_failure"])
    assert failure["class"] == receipt_failure
    if receipt_failure == "OSError":
        assert transfer_report["receiver_receipt_unpublished"] is True
        assert failure["errno"] == errno.ENOSPC
    else:
        exchange_facts = record(record(failure["details"])["transport"])
        assert exchange_facts["returncode"] == 255
        assert exchange_facts["control_lost"] is True
    assert transfer_report["cleanup_complete"] is False
    public = (artifacts.path / "session-report.json").read_bytes()
    assert b"receiver_receipt" not in public
    assert record(json.loads(public))["cleanup_complete"] is False


def test_device_free_cleanup_refuses_foreign_nested_bind_consumer(
    tmp_path: Path,
) -> None:
    """A container using a child of the owned home prevents recursive removal."""
    state = OwnedState(
        root=tmp_path,
        run_id="a" * 32,
        token=uuid.uuid4().hex,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    userdata = state.path / "userdata"
    userdata.mkdir()
    (userdata / "save").write_bytes(b"preserve")
    request: dict[str, object] = {
        "action": "image_remove_state",
        "timeout": 5,
        "host_root": str(tmp_path),
        "case_id": state.run_id,
        "token": state.token,
        "pin": pin,
        "uid": state.uid,
        "gid": state.gid,
    }

    class ConsumerOperations(Operations):
        def inspect_all(self) -> list[dict[str, object]]:
            return [
                {
                    "Id": "b" * 64,
                    "Config": {"Labels": {"io.gow.integration.owner": "foreign"}},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(userdata),
                            "Destination": "/data",
                        }
                    ],
                }
            ]

    try:
        with pytest.raises(NativeError, match="Container may still use"):
            ConsumerOperations(request).dispatch()
        assert (userdata / "save").read_bytes() == b"preserve"
    finally:
        state.remove(pin)


@pytest.mark.parametrize("limit", [True, 0, -1, 32 * 1024**3 + 1, "1024"])
def test_delivery_rejects_invalid_invocation_byte_envelope_before_children(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    limit: object,
) -> None:
    """Malformed or ceiling-growing requests never start a save/load pipeline."""
    transport, images, request, _, receipt = stream_inputs
    request["image_byte_limit"] = limit
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    assert not receipt.exists()
    assert "save_exit" not in caught.value.facts
    assert "ssh_exit" not in caught.value.facts
    assert "positive integer" in str(record(caught.value.facts["failure"])["message"])


def test_delivery_honors_smaller_invocation_limit_and_settles_pipeline(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """An actual save cannot inherit the global ceiling instead of its grant."""
    transport, images, request, _, receipt = stream_inputs
    request["image_byte_limit"] = 4096
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    assert caught.value.facts["byte_limit"] == 4096
    assert caught.value.facts["save_descendants_settled"] is True
    assert caught.value.facts["ssh_descendants_settled"] is True
    assert not receipt.exists()


def test_load_capacity_charges_actual_block_rounding_and_metadata_before_stream(
    tmp_path: Path,
) -> None:
    """A byte-only fitting load still refuses its actual expanded allocation."""
    observed = storage_observation(tmp_path)
    observed.update(available_bytes=4 * _GIB + 5 * 1024**2, allocation_unit=4096)
    phases = image_load_phases(1024**2, 262144)
    load = record(phases["load"])
    observations = dict.fromkeys(load, observed)
    with pytest.raises(native_remote.StorageAdmissionError) as caught:
        admit_storage(observations, {"load": load})
    assert caught.value.facts["phase"] == "load"
    assert caught.value.facts["reason"] == "bytes-insufficient"
    assert caught.value.facts["bytes"] == 6 * _GIB + 37 * 1024**2
    assert caught.value.facts["byte_reserve"] == 4 * _GIB


def test_load_capacity_refuses_unknown_allocation_geometry(tmp_path: Path) -> None:
    """Missing effective-writer geometry is not an implicit 4KiB allowance."""
    observed = storage_observation(tmp_path)
    observed.pop("allocation_unit")
    load = record(image_load_phases(1024**2, 262144)["load"])
    with pytest.raises(native_remote.StorageAdmissionError) as caught:
        admit_storage(dict.fromkeys(load, observed), {"load": load})
    assert caught.value.facts["reason"] == "allowance-unknown"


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


def adversarial_saved_archive(source: Path, kind: str) -> bytes:
    """Keep real selected config bytes while replacing only format-control records."""
    records: list[bytes] = []
    with tarfile.open(source, "r:") as archive:
        for member in archive:
            stream = archive.extractfile(member)
            assert stream is not None
            with stream:
                data = stream.read()
            if kind == "parents" and member.name == "layer/layer.tar":
                data = plain_layer("a0/b0/file", "a1/b1/file")
            records.append(tar_record(member.name, data))
    if kind == "names":
        records.extend(
            tar_record("m" * 100 + str(index) + ".json", b"{}") for index in range(4)
        )
    elif kind in ("alias", "extensions"):
        replacement = json.dumps(
            [{"Config": "config.json", "Layers": ["compressed.json"]}]
        ).encode()
        records.append(tar_record("compressed.json", zlib.compress(b"\0" * 4096)))
        if kind == "extensions":
            records.append(
                tar_record(
                    "././@LongLink", b"manifest.json\0", tarfile.GNUTYPE_LONGNAME
                )
            )
            records.append(pax_record("path", "innocent.json"))
            records.append(tar_record("manifest.json", replacement))
        else:
            records.append(tar_record("././manifest.json", replacement))
    return b"".join(records) + b"\0" * 1024


@pytest.mark.parametrize("side", ["sender", "receiver"])
@pytest.mark.parametrize("kind", ["alias", "extensions", "parents", "names"])
def test_actual_pipeline_refuses_archive_resource_and_name_ambiguities(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    side: str,
    kind: str,
) -> None:
    """Both maintained stream ends refuse before an invalid consumer can promote it."""
    transport, images, request, source, receipt = stream_inputs
    data = adversarial_saved_archive(source, kind)
    if kind == "parents":
        request.update(image_entry_limit=5, fixture_min_image_inodes=5)
        monkeypatch.setattr(native_image_archive, "MIN_IMAGE_INODES", 5)
    elif kind == "names":
        request["fixture_name_memory_limit"] = 512
        monkeypatch.setattr(native_image_archive, "_NAME_MEMORY_BYTES", 512)
    if side == "sender":
        source.write_bytes(data)
        with pytest.raises(ImageDeliveryError) as caught:
            transport.stream_image(images=images, value=request, timeout=5)
        failure = record(caught.value.facts["failure"])
        assert caught.value.facts["save_descendants_settled"] is True
        assert caught.value.facts["ssh_descendants_settled"] is True
    else:
        header = json.dumps({**request, "timeout": 5}, separators=(",", ":")).encode()
        framed = (
            b"GOWIMG1\n"
            + len(header).to_bytes(4, "big")
            + header
            + zlib.compress(data, wbits=31)
        )
        result = exchange(
            command=transport.observation_command(),
            payload=transport.control_prefix() + framed,
            timeout=7,
        )
        response = record(json.loads(result.stdout))
        assert response["ok"] is False
        remote = record(response["delivery_failure"])
        failure = record(remote["failure"])
        assert remote["load_descendants_settled"] is True
        assert result.facts["settled"] is True
        assert result.facts["exit_observed"] is True
        assert result.facts["stdout_eof"] is result.facts["stderr_eof"] is True
    assert failure["class"] == "ImageArchiveError"
    assert not receipt.exists()


def test_receiver_requires_admitted_parser_memory_before_starting_load(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """A missing parser memory grant prevents Docker from starting."""
    transport, images, request, _, receipt = stream_inputs
    phases = record(request["storage_phases"])
    state = record(record(phases["load"])["state"])
    state.pop("memory_bytes")
    load = record(phases["load"])
    load["state"] = state
    phases["load"] = load
    request["storage_phases"] = phases
    with pytest.raises(ImageDeliveryError) as caught:
        transport.stream_image(images=images, value=request, timeout=5)
    remote = record(caught.value.facts["remote_failure"])
    assert "load_exit" not in remote
    assert remote["wire_bytes"] == remote["raw_bytes"] == 0
    assert caught.value.facts["ssh_descendants_settled"] is True
    assert record(remote["failure"])["class"] == "NativeError"
    assert not receipt.exists()


def large_checked_frame(transport: SSHTransport) -> bytes:
    """Enlarge JSON whitespace, not executable code, above Linux's argv limit."""
    original = zlib.decompress(
        base64.b64decode(transport.control_prefix()[12:], validate=True)
    )
    padding = bytes(random.Random(17).choices(b" \t\r\n", k=1024 * 1024))  # noqa: S311 - deterministic nonsecret protocol fixture.
    encoded = base64.b64encode(zlib.compress(padding + original))
    frame = b"GOWSRC1\n" + len(encoded).to_bytes(4, "big") + encoded
    assert 128 * 1024 < len(frame) < 1024 * 1024
    return frame


def test_large_checked_source_uses_stdin_for_control_and_provider_children(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """The full maintained loader settles real children without source in argv."""
    supplied, _images, _request, _source, _receipt = stream_inputs
    transport = SSHTransport(
        supplied.config,
        files("batocera_gow.host")
        .joinpath("native_remote.py")
        .read_text(encoding="utf-8"),
    )
    frame = large_checked_frame(transport)
    assert (
        max(len(value.encode()) for value in transport.observation_command())
        < 32 * 1024
    )
    control = {"action": "image_snapshot", "timeout": 5}
    exchanged = exchange(
        command=transport.observation_command(),
        payload=frame + json.dumps(control).encode(),
        timeout=7,
    )
    assert json.loads(exchanged.stdout) == {
        "ok": True,
        "result": {"containers": [], "lobbies": []},
    }
    assert exchanged.facts["returncode"] == 0
    assert (
        exchanged.facts["settled"]
        is exchanged.facts["stdout_eof"]
        is exchanged.facts["stderr_eof"]
        is True
    )
    observer = ProviderObservation(
        command=transport.observation_command(),
        control_prefix=frame,
        request={"action": "provider-observe", "timeout": 2},
        deadline=time.monotonic() + 5,
    )
    observed = observer.finish(cleanup_timeout=2)
    assert observed["diagnostics"] == "failed"
    assert observed["exchange"]["settled"] is True
    assert (
        observed["exchange"]["stdout_eof"] is observed["exchange"]["stderr_eof"] is True
    )
    assert json.loads(observed["stdout"])["ok"] is False


def test_large_checked_source_frame_preserves_actual_image_stream_boundaries(
    stream_inputs: tuple[SSHTransport, DockerImages, dict[str, object], Path, Path],
) -> None:
    """Keep checked source, image framing and settled stream facts distinct."""
    transport, images, request, source, receipt = stream_inputs
    transport.source_frame = large_checked_frame(transport)
    result = transport.stream_image(images=images, value=request, timeout=7)
    assert json.loads(receipt.read_bytes())["identity"] == request["image_identity"]
    local = record(result["local_pipeline"])
    remote = record(result["pipeline"])
    assert local["raw_bytes"] == remote["raw_bytes"] == source.stat().st_size
    assert local["wire_bytes_sent"] == remote["wire_bytes"]
    assert local["save_exit"] == local["ssh_exit"] == remote["load_exit"] == 0
    assert remote["stdout_eof"] is remote["stderr_eof"] is remote["stdin_eof"] is True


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
