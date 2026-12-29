"""Observe original resource upload epochs."""

import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.common.records import NativeError
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.qualification.parent.roots import pin_parent_run_root
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
    scan_owned_process,
)
from tests.integration.local.native.retention.upload_fixtures import (
    public_upload_request,
    remove_uploaded_state,
)


def test_absent_cleanup_joins_original_allocation_and_later_upload_without_relabeling(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
) -> None:
    """Join saved epochs without rewriting the original allocation facts."""
    cleanup, state, _upload = uploaded_cleanup
    allocation = native_records.record(cleanup["retention_original"])
    before = json.dumps(allocation, sort_keys=True)
    assert allocation["development_snapshot"] is None
    assert allocation["development_mounts"] == []
    remove_uploaded_state(state)
    result = DockerObservation(cleanup).dispatch()
    assert result == {"removed": True, "already_absent": True, "non_use_verified": True}
    assert json.dumps(allocation, sort_keys=True) == before
    assert cleanup["target_identity"] is None
    assert not state.path.exists()


@pytest.mark.parametrize(
    "damage",
    [
        "missing-upload",
        "configuration",
        "owner-token",
        "freeze-id",
        "freeze-pin",
        "outside-owner",
        "original-resource",
        "mode",
    ],
)
def test_absent_cleanup_refuses_missing_or_changed_original_upload_epoch(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
    damage: str,
) -> None:
    """Refuse an upload epoch whose required original authority has changed."""
    cleanup, state, upload = uploaded_cleanup
    proof = native_records.record(cleanup["retention_upload"])
    owner = native_records.record(proof["request"])
    configuration = native_records.record(owner["configuration"])
    snapshot = native_records.record(proof["snapshot"])
    owner["configuration"] = configuration
    proof.update(request=owner, snapshot=snapshot)
    cleanup["retention_upload"] = proof
    if damage == "missing-upload":
        del cleanup["retention_upload"]
    elif damage == "configuration":
        configuration["development_mounts"] = []
    elif damage == "owner-token":
        owner["token"] = "f" * 64
    elif damage == "freeze-id":
        snapshot["snapshot"] = "f" * 32
    elif damage == "freeze-pin":
        snapshot["pin"] = [1, 0, stat.S_IFDIR, os.geteuid(), os.getegid()]
    elif damage == "outside-owner":
        runtime = (
            state.root
            / "test-runs/another-native-allocation"
            / ".native-control"
            / ("development-" + upload.identifier)
            / "runtime"
        )
        mounts = [
            {
                "source": str(runtime / "batocera_gow"),
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ]
        cleanup["development_mounts"] = owner["development_mounts"] = configuration[
            "development_mounts"
        ] = mounts
    elif damage == "original-resource":
        allocation = native_records.record(cleanup["retention_original"])
        resources = native_records.record(allocation["retention_resources"])
        resources["development_snapshot"] = "f" * 32
        allocation["retention_resources"] = resources
        cleanup["retention_original"] = allocation
    else:
        cleanup["execution_mode"] = "packaged"
    remove_uploaded_state(state)
    with pytest.raises(NativeError):
        DockerObservation(cleanup).dispatch()


def test_later_original_snapshot_pin_protects_renamed_live_upload_after_home_removal(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retain protection from a live descriptor to the renamed original upload."""
    cleanup, state, upload = uploaded_cleanup
    descriptor = os.open(
        upload.path / "runtime/.development-snapshot.json", os.O_RDONLY
    )
    moved = tmp_path / "renamed-upload"
    try:
        upload.path.rename(moved)
        remove_uploaded_state(state)

        scan_owned_process(monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid())
        with pytest.raises(NativeError, match="protected or unknown"):
            DockerObservation(cleanup).dispatch()
        assert moved.is_dir()
        assert not state.path.exists()
        retained = DockerObservation(public_upload_request(cleanup)).dispatch()
        assert retained["complete"] is True
        assert retained["protected"]
    finally:
        os.close(descriptor)
        if moved.exists():
            for path in moved.rglob("*"):
                if path.is_dir():
                    path.chmod(0o700)
            shutil.rmtree(moved)


@pytest.mark.parametrize("state_present", [False, True])
@pytest.mark.parametrize("parent_present", [False, True])
def test_public_original_upload_join_keeps_full_resource_protection_and_records(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
    *,
    state_present: bool,
    parent_present: bool,
) -> None:
    """Preserve original records and independent state and parent protections."""
    cleanup, state, upload = uploaded_cleanup
    request = public_upload_request(cleanup)
    original = native_records.record(request["retention_original"])
    before = json.dumps(original, sort_keys=True)
    assert request["local_root"] == str(state.root)
    proof = native_records.record(request["retention_upload"])
    owner = native_records.record(proof["request"])
    assert owner["local_root"] == "/etc/wolf"
    assert owner["target_identity"] is None
    with tempfile.TemporaryDirectory(prefix="gp-", dir="/tmp") as directory:
        if parent_present:
            request["retention_parent_roots"] = [
                pin_parent_run_root(
                    Path(directory),
                    owner="d" * 32,
                    image=str(request["image"]),
                    build_id=str(request["build_id"]),
                    required=1,
                )
            ]
        if not state_present:
            remove_uploaded_state(state)
        request["state_only"] = True
        observer = DockerObservation(request)
        observed = observer.dispatch()
        assert observed["complete"] is True, observed
        assert bool(observed["protected"]) is (state_present or parent_present)
        assert state.path.exists() is state_present
        assert upload.path.exists() is state_present
        assert json.dumps(original, sort_keys=True) == before
        assert observer.request is request
        assert request["target_identity"] == original["target_identity"]


@pytest.mark.parametrize(
    "damage",
    [
        "machine",
        "top-snapshot",
        "configuration",
        "owner-config-root",
        "top-root",
        "mode",
        "freeze",
        "owner-token",
        "resources",
        "allocation",
    ],
)
def test_public_original_upload_join_refuses_forged_or_changed_projection(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
    damage: str,
) -> None:
    """Reject forged projections instead of replacing the saved upload authority."""
    cleanup, state, _upload = uploaded_cleanup
    request = public_upload_request(cleanup)
    proof = native_records.record(request["retention_upload"])
    owner = native_records.record(proof["request"])
    configuration = native_records.record(owner["configuration"])
    snapshot = native_records.record(proof["snapshot"])
    owner["configuration"] = configuration
    proof.update(request=owner, snapshot=snapshot)
    request["retention_upload"] = proof
    if damage == "machine":
        request["target_identity"] = {"machine_id": "0" * 32}
    elif damage == "top-snapshot":
        request["development_snapshot"] = "f" * 32
    elif damage == "configuration":
        configuration["development_snapshot"] = "f" * 32
    elif damage == "owner-config-root":
        configuration["local_root"] = "/unexpected-root"
    elif damage == "top-root":
        request["local_root"] = "/unexpected-root"
    elif damage == "mode":
        request["execution_mode"] = "packaged"
    elif damage == "freeze":
        del snapshot["pin"]
    elif damage == "owner-token":
        owner["token"] = "f" * 64
    elif damage == "resources":
        resources = native_records.record(request["retention_resources"])
        resources["containers"] = ["f" * 64]
        request["retention_resources"] = resources
    else:
        request["uid"] = 65534
    remove_uploaded_state(state)
    with pytest.raises(NativeError):
        DockerObservation(request).dispatch()


@pytest.mark.parametrize("public", [False, True])
@pytest.mark.parametrize(
    "captured", ["matching", "absent", "foreign-id", "foreign-inode", "foreign-owner"]
)
def test_intermediate_original_freeze_checkpoint_requires_identical_saved_identity(
    intermediate_upload_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
    captured: str,
    *,
    public: bool,
) -> None:
    """Admit only identical or absent intermediate original freeze identities."""
    cleanup, state, _upload = intermediate_upload_cleanup
    allocation = native_records.record(cleanup["retention_original"])
    freeze = native_records.record(allocation["retention_snapshot"])
    if captured == "absent":
        allocation["retention_snapshot"] = None
    elif captured == "foreign-id":
        allocation["retention_snapshot"] = {**freeze, "snapshot": "f" * 32}
    elif captured in {"foreign-inode", "foreign-owner"}:
        pin = native_records.sequence(freeze["pin"])
        if captured == "foreign-inode":
            pin[1] = native_records.text_number(pin[1]) + 1
        else:
            pin[3] = os.geteuid() + 1
        allocation["retention_snapshot"] = {**freeze, "pin": pin}
    cleanup["retention_original"] = allocation
    request = public_upload_request(cleanup) if public else cleanup
    before = json.dumps(allocation, sort_keys=True)
    remove_uploaded_state(state)
    if captured in {"matching", "absent"}:
        observed = DockerObservation(request).dispatch()
        if public:
            assert observed["complete"] is True
            assert observed["protected"] == []
        else:
            assert observed == {
                "removed": True,
                "already_absent": True,
                "non_use_verified": True,
            }
    else:
        with pytest.raises(NativeError, match="identity cannot be replaced"):
            DockerObservation(request).dispatch()
    assert json.dumps(allocation, sort_keys=True) == before
    assert not state.path.exists()


def test_intermediate_original_freeze_checkpoint_keeps_live_alias_protection(
    intermediate_upload_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the intermediate original pin effective for a live renamed alias."""
    cleanup, state, upload = intermediate_upload_cleanup
    descriptor = os.open(
        upload.path / "runtime/.development-snapshot.json", os.O_RDONLY
    )
    moved = tmp_path / "renamed-intermediate-upload"
    try:
        upload.path.rename(moved)
        remove_uploaded_state(state)

        scan_owned_process(monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid())
        with pytest.raises(NativeError, match="protected or unknown"):
            DockerObservation(cleanup).dispatch()
        observed = DockerObservation(public_upload_request(cleanup)).dispatch()
        assert observed["complete"] is True
        assert observed["protected"]
        assert moved.is_dir()
        assert not state.path.exists()
    finally:
        os.close(descriptor)
        if moved.exists():
            for path in moved.rglob("*"):
                if path.is_dir():
                    path.chmod(0o700)
            shutil.rmtree(moved)
