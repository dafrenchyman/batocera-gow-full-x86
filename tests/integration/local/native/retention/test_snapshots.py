"""Observe original resource snapshots."""

import base64
import json
import multiprocessing
import shutil
import tempfile
from multiprocessing.connection import Connection
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.common.records import NativeError
from batocera_gow.host.development.remote import SnapshotUpload
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.qualification.parent.roots import pin_parent_run_root
from batocera_gow.host.remote_payload.native.retention import (
    references as retention_references,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.remote_payload.native.target import Operations
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
    absent_cleanup_request,
)
from tests.integration.local.native.retention.snapshot_fixtures import (
    snapshot_container,
)


@pytest.mark.parametrize("present", [False, True])
def test_original_frozen_snapshot_pin_survives_state_retirement(
    original: tuple[dict[str, object], OwnedState],
    *,
    present: bool,
) -> None:
    """The maintained upload/freeze producer supplies the retained original pin."""
    request, state = original
    snapshot_id = "e" * 32
    reservation = OwnedState(
        root=state.root,
        run_id="native-session-reservation",
        token="f" * 64,
        uid=state.uid,
        gid=state.gid,
    )
    reservation_pin = reservation.allocate()
    upload = SnapshotUpload(reservation.path, snapshot_id)
    upload.begin()
    payloads = {
        ".development-snapshot.json": json.dumps(
            {"mode": "development", "snapshot": snapshot_id, "mounts": ["batocera_gow"]}
        ).encode(),
        "batocera_gow/__init__.py": b"",
    }
    upload.put(
        [
            {"name": name, "content": base64.b64encode(data).decode("ascii")}
            for name, data in payloads.items()
        ]
    )
    freeze = Operations(
        {
            **request,
            "action": "image_development_freeze",
            "case_id": reservation.run_id,
            "run_id": reservation.run_id,
            "token": reservation.token,
            "pin": reservation_pin,
            "snapshot_id": snapshot_id,
            "files": list(payloads),
        }
    ).dispatch()
    request.update(
        execution_mode="development",
        development_snapshot=snapshot_id,
        retention_snapshot=freeze["retention_snapshot"],
        development_mounts=[
            {
                "source": str(upload.path / "runtime/batocera_gow"),
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ],
    )
    resources = native_records.record(request["retention_resources"])
    resources["development_snapshot"] = snapshot_id
    request["retention_resources"] = resources
    # The upload is now readonly; restore only these test-owned directories for
    # fixture cleanup, never application or user output.
    (upload.path / "runtime/batocera_gow").chmod(0o755)
    (upload.path / "runtime").chmod(0o755)
    if not present:
        shutil.rmtree(reservation.path)
    observed = DockerObservation(request).dispatch()
    assert observed["complete"] is True
    assert bool(observed["protected"]) is present
    mounts = request["development_mounts"]
    for source in ("/outside/deep/snapshot/runtime/batocera_gow", "/short", "/"):
        request["development_mounts"] = [
            {
                "source": source,
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ]
        with pytest.raises(NativeError):
            DockerObservation(request).dispatch()
    request["development_mounts"] = mounts
    del request["retention_snapshot"]
    with pytest.raises(NativeError):
        DockerObservation(request).dispatch()


def _produce_parent_pin(
    root: Path, request: dict[str, object], pipe: Connection
) -> None:
    """Create a genuine original capability in a child whose lifetime can settle."""
    try:
        pipe.send(
            pin_parent_run_root(
                root,
                owner="d" * 32,
                image=str(request["image"]),
                build_id=str(request["build_id"]),
                required=1,
            )
        )
    finally:
        pipe.close()


@pytest.mark.parametrize(
    ("present", "live_creator"), [(False, False), (True, False), (False, True)]
)
def test_original_parent_root_pins_require_actual_non_use_and_settled_creator(
    original: tuple[dict[str, object], OwnedState],
    *,
    present: bool,
    live_creator: bool,
) -> None:
    """A missing root never substitutes for observing the original creator."""
    request, _state = original
    with tempfile.TemporaryDirectory(prefix="gp-", dir="/tmp") as temporary:
        root = Path(temporary)
        if live_creator:
            pin = pin_parent_run_root(
                root,
                owner="d" * 32,
                image=str(request["image"]),
                build_id=str(request["build_id"]),
                required=1,
            )
        else:
            context = multiprocessing.get_context("fork")
            reader, writer = context.Pipe(duplex=False)
            child = context.Process(
                target=_produce_parent_pin, args=(root, request, writer)
            )
            child.start()
            writer.close()
            try:
                assert reader.poll(5)
                pin = native_records.record(reader.recv())
                child.join(timeout=5)
                assert child.exitcode == 0
            finally:
                if child.is_alive():
                    child.terminate()
                    child.join(timeout=5)
                reader.close()
        request["retention_parent_roots"] = [pin]
        if not present:
            shutil.rmtree(root)
        observed = DockerObservation(request).dispatch()
        assert observed["complete"] is True
        assert bool(observed["protected"]) is (present or live_creator)
        # A deliberate forged root is refusal input, never an allocation target.
        changed = dict(pin, root="/tmp/not-a-parent-input-root")  # noqa: S108
        request["retention_parent_roots"] = [changed]
        with pytest.raises(NativeError):
            DockerObservation(request).dispatch()


def test_native_snapshot_retirement_observes_specific_snapshot_not_its_present_owner(
    frozen_snapshot: tuple[dict[str, object], SnapshotUpload],
    tmp_path: Path,
) -> None:
    """An unrelated absent bind is considered, not removed from the inventory."""
    request, upload = frozen_snapshot
    observer = DockerObservation(request)
    observer.containers = [snapshot_container(tmp_path / "unrelated-missing-source")]
    observed = observer.dispatch()
    assert observed == {"snapshot": "e" * 32, "removed": True, "non_use_verified": True}
    assert not upload.path.exists()
    assert not upload.receipt.exists()
    assert Path(str(request["host_root"])).exists()
    assert Path(
        str(request["host_root"]), "test-runs", str(request["case_id"])
    ).exists()


@pytest.mark.parametrize(
    "consumer",
    ["bind", "missing-bind", "mount", "fd", "mapping", "unknown", "late-bind"],
)
def test_native_snapshot_retirement_refuses_live_aliases_unknown_or_new_consumers(
    frozen_snapshot: tuple[dict[str, object], SnapshotUpload],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    consumer: str,
) -> None:
    """Refuse retirement with aliases, incomplete visibility or late consumers."""
    request, upload = frozen_snapshot
    observer = DockerObservation(request)
    process = tmp_path / "proc/123"
    if consumer == "bind":
        alias = tmp_path / "snapshot-alias"
        alias.symlink_to(upload.path, target_is_directory=True)
        observer.containers = [snapshot_container(alias)]
    elif consumer == "missing-bind":
        observer.containers = [
            snapshot_container(upload.path / "missing-original-member")
        ]
    elif consumer == "mount":
        (process / "mountinfo").write_text(
            f"2 1 8:1 {upload.path} /mnt/snapshot-alias rw - ext4 /dev/root rw\n",
            encoding="utf-8",
        )
    elif consumer == "fd":
        (process / "fd/4").symlink_to(upload.path / "runtime/batocera_gow/__init__.py")
    elif consumer == "mapping":
        (process / "maps").write_text(
            f"1000-2000 r--p 00000000 08:01 1 "
            f"{upload.path}/runtime/batocera_gow/__init__.py\n",
            encoding="utf-8",
        )
    elif consumer == "unknown":
        (process / "maps").unlink()
    else:
        scan = scan_local
        rounds = 0

        def new_consumer(matches: ReferenceMatches, _proc: Path, _system: Path) -> None:
            nonlocal rounds
            rounds += 1
            if rounds == 2:
                observer.containers = [snapshot_container(upload.path)]
            scan(matches, tmp_path / "proc", tmp_path / "sys")

        monkeypatch.setattr(retention_references, "scan_local", new_consumer)
    with pytest.raises(NativeError):
        observer.dispatch()
    assert upload.path.is_dir()
    assert upload.receipt.is_file()
    assert (upload.path / "runtime/.development-snapshot.json").is_file()


def test_absent_case_scope_does_not_retire_or_hide_global_snapshot_use(
    frozen_snapshot: tuple[dict[str, object], SnapshotUpload],
) -> None:
    """Keep a global frozen snapshot protected outside the absent case scope."""
    request, upload = frozen_snapshot
    state = OwnedState(
        root=Path(str(request["host_root"])),
        run_id="0123456789abcdef-0003-system",
        token="f" * 64,
        uid=int(str(request["uid"])),
        gid=int(str(request["gid"])),
    )
    request.update(
        case_id=state.run_id,
        run_id=state.run_id,
        token=state.token,
        pin=state.allocate(),
        canonical_id="system/packaged-runtime",
        execution_mode="development",
        development_snapshot=upload.identifier,
        development_mounts=[
            {
                "source": str(upload.path / "runtime/batocera_gow"),
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ],
    )
    resources = native_records.record(request["retention_resources"])
    resources["development_snapshot"] = upload.identifier
    request["retention_resources"] = resources
    shutil.rmtree(state.path)
    before = upload.receipt.read_bytes()
    result = DockerObservation(absent_cleanup_request(request)).dispatch()
    assert result == {"removed": True, "already_absent": True, "non_use_verified": True}
    assert upload.path.is_dir()
    assert upload.receipt.read_bytes() == before
    retained = DockerObservation({**request, "action": "retention_inspect"}).dispatch()
    assert retained["complete"] is True
    assert retained["protected"]
