"""Require independent non-use and settled receiver evidence before removal."""

import fcntl
import json
import os
import uuid
from importlib.resources import files
from pathlib import Path

import pytest

import batocera_gow.common.files as native_files
from batocera_gow.common.records import NativeError, record
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import DockerImages
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from tests.integration.local.native.delivery.target_fixtures import DockerOnlyOperations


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
        "root_pin": native_files.identity(tmp_path.stat()),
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
        .joinpath("remote_payload/native/request.py")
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
        .joinpath("remote_payload/native/request.py")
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
