"""Real transfer ownership and private settlement-evidence assertions."""

import base64
import errno
import json
import stat
import tarfile
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.delivery.admission import local_evidence_admission
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import BuildSnapshot, LocalImages
from batocera_gow.host.remote_payload.native.target import Operations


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
            return {"root_pin": native_files.identity(Path(self.host_root).stat())}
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
