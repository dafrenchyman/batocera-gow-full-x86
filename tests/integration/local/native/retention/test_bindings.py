"""Observe original resource bindings."""

import os
import shutil
import stat
import uuid
from pathlib import Path

import pytest

import batocera_gow.common.records as native_records
import batocera_gow.host.remote_payload.native.namespace as native_namespace
from batocera_gow.common.records import NativeError
from batocera_gow.host.remote_payload.native.state import OwnedState
from tests.integration.local.native.retention.allocation_fixtures import (
    DockerObservation,
    absent_cleanup_request,
    scan_owned_process,
)


def test_absent_original_state_is_observed_without_reopening_or_effects(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Observe pinned absence without recreating the original state."""
    request, state = original
    result = DockerObservation(request).dispatch()
    assert result["complete"] is True
    assert result["protected"] == []
    assert not state.path.exists()
    assert set(state.path.parent.iterdir()) == set()


@pytest.mark.parametrize(
    "damage", ["pin", "machine", "root", "run", "resources", "container"]
)
def test_missing_or_changed_original_bindings_refuse(
    original: tuple[dict[str, object], OwnedState], damage: str
) -> None:
    """Refuse missing or changed original authority rather than infer ownership."""
    request, _state = original
    if damage == "pin":
        request["pin"] = {}
    elif damage == "machine":
        request["target_identity"] = {"machine_id": "0" * 32}
    elif damage == "root":
        request["root_pin"] = [0, 1, stat.S_IFDIR, 0, 0]
    elif damage == "run":
        request["run_id"] = "another-original-case"
    elif damage == "resources":
        del request["retention_resources"]
    else:
        request["expected_container"] = {"name": "unrelated"}
    with pytest.raises(NativeError):
        DockerObservation(request).dispatch()


@pytest.mark.parametrize("source", ["Mounts", "Binds"])
@pytest.mark.parametrize("running", [False, True])
def test_every_container_including_stopped_alias_binds_protects(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    source: str,
    *,
    running: bool,
) -> None:
    """Protect aliases in every container, including stopped containers."""
    request, state = original
    alias = tmp_path / "bind-alias"
    alias.symlink_to(state.path.parent, target_is_directory=True)
    container: dict[str, object] = {
        "Id": "d" * 64,
        "Name": "/foreign",
        "Image": "sha256:" + "e" * 64,
        "State": {"Running": running},
        "Config": {"Labels": {}},
        "Mounts": [{"Type": "bind", "Source": str(alias), "Destination": "/data"}]
        if source == "Mounts"
        else [],
        "HostConfig": {
            "Binds": [str(alias) + ":/data:ro"] if source == "Binds" else None
        },
    }
    observer = DockerObservation(request)
    observer.containers = [container]
    result = observer.dispatch()
    assert result["complete"] is True
    assert any(
        "container bind" in str(reason)
        for reason in native_records.sequence(result["protected"])
    )
    assert alias.is_symlink()
    assert not state.path.exists()


def test_missing_container_bind_visibility_defers(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Defer when an external container lacks complete bind visibility."""
    request, _state = original
    observer = DockerObservation(request)
    observer.containers = [
        {"Id": "d" * 64, "Name": "/unrelated", "Config": {"Labels": {}}, "Mounts": []}
    ]
    result = observer.dispatch()
    assert result["complete"] is False
    assert result["protected"]


def test_present_replacement_state_remains_protected(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Leave replacement bytes untouched despite historical state ownership."""
    request, state = original
    state.path.mkdir()
    foreign = state.path / "foreign"
    foreign.write_bytes(b"preserve")
    result = DockerObservation(request).dispatch()
    assert result["protected"]
    assert foreign.read_bytes() == b"preserve"


def test_ssh_docker_inventory_alone_cannot_prove_etc_wolf_binding(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Require kernel binding proof independently of the Docker inventory."""
    request, state = original
    request["local_root"] = "/etc/wolf"
    resources = native_records.record(request["retention_resources"])
    resources["shared_container"] = "f" * 64
    request["retention_resources"] = resources
    observer = DockerObservation(request)
    observer.containers = [
        {
            "Id": "f" * 64,
            "Name": "/wolf",
            "Config": {"Labels": {}},
            "State": {"Running": True, "Pid": os.getpid()},
            "Mounts": [
                {
                    "Type": "bind",
                    "Source": str(state.root),
                    "Destination": "/etc/wolf",
                    "RW": True,
                }
            ],
            "HostConfig": {"Binds": [str(state.root) + ":/etc/wolf:rw"]},
        }
    ]
    try:
        observed = observer.dispatch()
    except NativeError:
        return
    assert observed["complete"] is False
    assert observed["protected"]


@pytest.mark.skipif(
    os.geteuid() != 0 or os.getegid() != 0,
    reason="fixed local helper requires actual root",
)
@pytest.mark.parametrize(
    ("root_present", "held_root"), [(False, False), (True, False), (False, True)]
)
def test_original_local_namespace_absence_is_inspected_before_generic_root_check(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    root_present: bool,
    held_root: bool,
) -> None:
    """Inspect the original namespace lifetime before interpreting missing roots."""
    request, _old_state = original
    run_id = uuid.uuid4().hex
    # LocalNamespace validates this exact randomized, test-owned root contract.
    root = Path("/tmp") / ("gow-native-" + run_id)  # noqa: S108
    value: dict[str, object] = {
        "root": str(root),
        "run_id": run_id,
        "owner_token": "a" * 64,
        "image": request["image"],
        "build_id": request["build_id"],
        "target_identity": request["target_identity"],
        "pin": None,
    }
    request.update(
        target_kind="local",
        target="local",
        host_root=str(root),
        local_root=str(root),
        local_namespace=value,
    )
    namespace = native_namespace.LocalNamespace(request)
    response = namespace.create()
    descriptor = -1
    try:
        request["local_namespace"] = response["local_namespace"]
        state = OwnedState(
            root=root,
            run_id=str(request["case_id"]),
            token=str(request["token"]),
            uid=1000,
            gid=1000,
        )
        request["pin"] = state.allocate()
        request["root_pin"] = native_records.record(request["pin"])["root"]
        shutil.rmtree(state.path)
        if held_root:
            descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)

            scan_owned_process(
                monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid()
            )
        if not root_present:
            (root / "test-runs").rmdir()
            (root / ".native-local-owner").unlink()
            root.rmdir()
        observed = DockerObservation(request).dispatch()
        assert observed["complete"] is True, observed
        assert bool(observed["protected"]) is (root_present or held_root)
        assert root.exists() is root_present
        if root_present:
            reconciled = DockerObservation(absent_cleanup_request(request)).dispatch()
            assert reconciled == {
                "removed": True,
                "already_absent": True,
                "non_use_verified": True,
            }
            assert root.is_dir()
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if root.exists():
            shutil.rmtree(root)


def test_development_without_original_snapshot_pin_defers(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Refuse development mounts lacking their original frozen snapshot pin."""
    request, state = original
    source = (
        state.path
        / ".native-control"
        / ("development-" + "e" * 32)
        / "runtime/batocera_gow"
    )
    request.update(
        execution_mode="development",
        development_snapshot="e" * 32,
        development_mounts=[
            {
                "source": str(source),
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ],
    )
    resources = native_records.record(request["retention_resources"])
    resources["development_snapshot"] = "e" * 32
    request["retention_resources"] = resources
    with pytest.raises(NativeError):
        DockerObservation(request).dispatch()


def test_unobserved_original_resource_is_not_silently_omitted(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Reject an original resource omitted from the retained resource envelope."""
    request, _state = original
    request["container_id"] = "e" * 64
    with pytest.raises(NativeError, match="omitted"):
        DockerObservation(request).dispatch()


def test_mount_backing_names_are_not_host_path_metadata_probes(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
) -> None:
    """Filesystem-relative mount roots need not be walkable host pathnames."""
    request, _state = original
    blocker = tmp_path / "not-a-directory"
    blocker.write_bytes(b"not a mount backing path")
    (tmp_path / "proc/123/mountinfo").write_text(
        f"2 1 8:1 {blocker}/subtree /mnt/unrelated rw - ext4 /dev/root rw\n",
        encoding="utf-8",
    )
    observed = DockerObservation(request).dispatch()
    assert observed["complete"] is True, observed
    assert observed["protected"] == []
    assert blocker.read_bytes() == b"not a mount backing path"
