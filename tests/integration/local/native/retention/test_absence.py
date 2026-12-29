"""Observe original resource absence."""

import shutil
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
from batocera_gow.common.records import NativeError
from batocera_gow.host.output.local_references import scan_local
from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.remote_payload.native.retention import (
    observer as retention_observer,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
    absent_cleanup_request,
)
from tests.integration.local.native.retention.snapshot_fixtures import (
    snapshot_container,
)


@pytest.mark.parametrize("kind", ["reservation", "preparation", "system"])
def test_original_absent_preparation_and_system_states_reconcile_without_effects(
    original: tuple[dict[str, object], OwnedState],
    kind: str,
) -> None:
    """Reconcile only the actually absent original preparation or system state."""
    request, previous = original
    run_id = {
        "reservation": "native-session-reservation",
        "preparation": "native-image-preparation-01234567",
        "system": "0123456789abcdef-0002-system",
    }[kind]
    state = OwnedState(
        root=previous.root,
        run_id=run_id,
        token="d" * 64,
        uid=previous.uid,
        gid=previous.gid,
    )
    request.update(
        case_id=run_id,
        run_id=run_id,
        token=state.token,
        pin=state.allocate(),
        canonical_id="system/packaged-runtime" if kind == "system" else None,
    )
    shutil.rmtree(state.path)
    cleanup = absent_cleanup_request(request)
    observer = DockerObservation(cleanup)
    result = observer.dispatch()
    assert result == {"removed": True, "already_absent": True, "non_use_verified": True}
    assert observer.request is cleanup
    assert observer.request["target_identity"] is None
    assert not state.path.exists()
    assert state.path.parent.is_dir()


@pytest.mark.parametrize(
    "damage",
    [
        "missing-original",
        "original-machine",
        "token",
        "allocation",
        "parent",
        "recreated",
    ],
)
def test_absent_state_reconciliation_refuses_changed_or_missing_original_authority(
    original: tuple[dict[str, object], OwnedState],
    damage: str,
) -> None:
    """Reject missing or changed historical authority and preserve replacements."""
    request, state = original
    cleanup = absent_cleanup_request(request)
    historical = native_records.record(cleanup["retention_original"])
    cleanup["retention_original"] = historical
    if damage == "missing-original":
        del cleanup["retention_original"]
    elif damage == "original-machine":
        historical["target_identity"] = {"machine_id": "0" * 32}
    elif damage == "token":
        cleanup["token"] = "e" * 64
    elif damage == "allocation":
        incomplete = {
            key: value
            for key, value in native_records.record(request["pin"]).items()
            if key != "marker"
        }
        historical["pin"] = cleanup["pin"] = incomplete
    elif damage == "parent":
        state.path.parent.rename(state.root / "original-test-runs")
        state.path.parent.mkdir()
    else:
        state.path.mkdir()
        (state.path / "foreign").write_bytes(b"preserve recreated state")
    with pytest.raises((NativeError, OSError)):
        DockerObservation(cleanup).dispatch()
    if damage == "recreated":
        assert (state.path / "foreign").read_bytes() == b"preserve recreated state"


@pytest.mark.parametrize(
    "consumer", ["bind", "mount", "fd", "mapping", "unknown", "new-state"]
)
def test_absent_state_reconciliation_requires_fresh_complete_resource_nonuse(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    consumer: str,
) -> None:
    """Repeat complete non-use checks before reconciling an absent original."""
    request, state = original
    observer = DockerObservation(absent_cleanup_request(request))
    process = tmp_path / "proc/123"
    if consumer == "bind":
        alias = tmp_path / "absent-original-state-alias"
        alias.symlink_to(state.path, target_is_directory=True)
        observer.containers = [snapshot_container(alias)]
    elif consumer == "mount":
        (process / "mountinfo").write_text(
            f"2 1 8:1 {state.path} /mnt/original-alias rw - ext4 /dev/root rw\n",
            encoding="utf-8",
        )
    elif consumer == "fd":
        (process / "fd/4").symlink_to(state.path / "original-file")
    elif consumer == "mapping":
        (process / "maps").write_text(
            f"1000-2000 r--p 00000000 08:01 1 {state.path}/original-file\n",
            encoding="utf-8",
        )
    elif consumer == "unknown":
        (process / "maps").unlink()
    else:
        scan = scan_local

        def recreate(matches: ReferenceMatches, _proc: Path, _system: Path) -> None:
            state.path.mkdir()
            (state.path / "foreign").write_bytes(b"preserve racing replacement")
            scan(matches, tmp_path / "proc", tmp_path / "sys")

        monkeypatch.setattr(retention_observer, "scan_local", recreate)
    with pytest.raises(NativeError):
        observer.dispatch()
    if consumer == "new-state":
        assert (state.path / "foreign").read_bytes() == b"preserve racing replacement"
