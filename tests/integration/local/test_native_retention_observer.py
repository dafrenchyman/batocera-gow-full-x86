"""Readonly retirement observations over original allocations and Docker records."""

import base64
import errno
import json
import multiprocessing
import os
import select
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Sequence
from multiprocessing.connection import Connection
from pathlib import Path

import pytest

from batocera_gow.host import native_remote, output_references
from batocera_gow.host.development_remote import SnapshotUpload
from batocera_gow.host.native_remote import NativeError, Operations, OwnedState
from batocera_gow.host.parent_input_remote import pin_parent_run_root
from tests.integration.local.test_output_references import synthetic_proc


def _scan_owned_process(
    *, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pid: int
) -> None:
    """Run the public scanner over a proc view exposing only the owned actor."""
    proc = tmp_path / "owned-proc"
    system = tmp_path / "owned-sys"
    proc.mkdir()
    (proc / "self").symlink_to("/proc/self", target_is_directory=True)
    (proc / str(pid)).symlink_to(Path("/proc") / str(pid), target_is_directory=True)
    (system / "block").mkdir(parents=True)

    def scan(
        matches: output_references.ReferenceMatches, _proc: Path, _sys: Path
    ) -> None:
        output_references.scan_local(matches=matches, proc_root=proc, sys_root=system)

    monkeypatch.setattr(native_remote, "scan_local", scan)


class DockerObservation(Operations):
    """Replace only the external Docker/API boundary with structured observations."""

    containers: Sequence[dict[str, object]] = ()
    lobbies: Sequence[dict[str, object]] = ()

    def docker(self, *args: str) -> str:
        """Return the declared complete external container inventory."""
        if args != ("ps", "-aq", "--no-trunc"):
            raise AssertionError(args)
        return "\n".join(str(row["Id"]) for row in self.containers)

    def _command_result(
        self, argv: list[str], data: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        assert data is None
        assert argv == ["docker", "inspect", *[row["Id"] for row in self.containers]]
        return subprocess.CompletedProcess(argv, 0, json.dumps(self.containers), "")

    def api(
        self, endpoint: str, payload: dict[str, object] | None = None
    ) -> dict[str, object]:
        """Return only the external lobbies observation used by the guard."""
        assert endpoint == "lobbies"
        assert payload is None
        return {"success": True, "lobbies": self.lobbies}


@pytest.fixture
def original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[dict[str, object], OwnedState]:
    """Obtain allocation pins from the actual producer, then remove only that home."""
    root = tmp_path / "state"
    root.mkdir()
    case_id = "0123456789abcdef-0001-system"
    state = OwnedState(
        root=root,
        run_id=case_id,
        token="a" * 64,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    request: dict[str, object] = {
        "action": "retention_inspect",
        "timeout": 5,
        "host_root": str(root),
        "local_root": str(root),
        "root_pin": pin["root"],
        "pin": pin,
        "case_id": case_id,
        "run_id": case_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "image": "sha256:" + "b" * 64,
        "build_id": "c" * 32,
        "target_kind": "ssh",
        "target": "fixture",
        "target_identity": native_remote.retention_target_identity(),
        "retention_resources": {
            "containers": [],
            "lobbies": [],
            "development_snapshot": None,
            "shared_container": None,
        },
    }
    shutil.rmtree(state.path)
    proc, system = synthetic_proc(tmp_path)
    original_scan = output_references.scan_local

    def scan(
        matches: output_references.ReferenceMatches, _proc: Path, _sys: Path
    ) -> None:
        original_scan(matches, proc, system)

    monkeypatch.setattr(native_remote, "scan_local", scan)
    monkeypatch.setattr(DockerObservation, "containers", [])
    monkeypatch.setattr(DockerObservation, "lobbies", [])
    return request, state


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
        for reason in native_remote.sequence(result["protected"])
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


def test_actual_deleted_original_directory_descriptor_protects(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Protect the removed original through its actual still-open descriptor."""
    request, state = original
    request["pin"] = state.allocate()
    descriptor = os.open(state.path, os.O_RDONLY | os.O_DIRECTORY)
    shutil.rmtree(state.path)

    try:
        _scan_owned_process(monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid())
        result = DockerObservation(request).dispatch()
        assert result["complete"] is True, result
        assert any(
            "process" in str(reason)
            for reason in native_remote.sequence(result["protected"])
        )
        assert not state.path.exists()
    finally:
        os.close(descriptor)


def test_process_mount_alias_and_mapping_protect_absent_state(
    original: tuple[dict[str, object], OwnedState], tmp_path: Path
) -> None:
    """Retain protection from an observed mount alias after pathname removal."""
    request, state = original
    process = tmp_path / "proc/123"
    (process / "mountinfo").write_text(
        f"2 1 8:1 {state.path} /mnt/alias rw - ext4 /dev/root rw\n", encoding="utf-8"
    )
    result = DockerObservation(request).dispatch()
    assert result["complete"] is True
    assert any(
        "mount namespace" in str(reason)
        for reason in native_remote.sequence(result["protected"])
    )


def test_unreadable_process_observation_cannot_prove_non_use(
    original: tuple[dict[str, object], OwnedState], tmp_path: Path
) -> None:
    """Refuse non-use when a process mapping observation is unavailable."""
    request, _state = original
    (tmp_path / "proc/123/maps").unlink()
    result = DockerObservation(request).dispatch()
    assert result["complete"] is False
    assert result["protected"]


@pytest.mark.parametrize("kind", ["cwd", "fd", "mmap"])
def test_live_child_keeps_deleted_original_state_protected(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    kind: str,
) -> None:
    """Actual child cwd, descriptors and mappings survive removal of their names."""
    request, state = original
    request["pin"] = state.allocate()
    data = state.path / "held-data"
    data.write_bytes(b"original private bytes")
    fixture = Path(__file__).with_name("output_reference_fixture.py")
    # Qualified interpreter and maintained fixture argv; no shell is involved.
    with subprocess.Popen(  # noqa: S603
        [sys.executable, "-S", str(fixture), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        child.stdin.write(
            json.dumps(
                {"path": str(state.path if kind == "cwd" else data), "kind": kind}
            )
            + "\n"
        )
        child.stdin.flush()
        try:
            assert select.select([child.stdout], [], [], 5)[0]
            assert child.stdout.readline() == "ready\n"
            shutil.rmtree(state.path)

            _scan_owned_process(
                monkeypatch=monkeypatch, tmp_path=tmp_path, pid=child.pid
            )
            observed = DockerObservation(request).dispatch()
            assert observed["complete"] is True, observed
            assert any(
                "process" in str(reason)
                for reason in native_remote.sequence(observed["protected"])
            )
            assert not state.path.exists()
        finally:
            child.stdin.write("\n")
            child.stdin.flush()
            child.wait(timeout=5)


def test_ssh_docker_inventory_alone_cannot_prove_etc_wolf_binding(
    original: tuple[dict[str, object], OwnedState],
) -> None:
    """Require kernel binding proof independently of the Docker inventory."""
    request, state = original
    request["local_root"] = "/etc/wolf"
    resources = native_remote.record(request["retention_resources"])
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
    namespace = native_remote.LocalNamespace(request)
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
        request["root_pin"] = native_remote.record(request["pin"])["root"]
        shutil.rmtree(state.path)
        if held_root:
            descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)

            _scan_owned_process(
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
            reconciled = DockerObservation(_absent_cleanup_request(request)).dispatch()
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
    resources = native_remote.record(request["retention_resources"])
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


@pytest.mark.parametrize("kind", ["fd", "mmap"])
def test_renamed_original_tree_keeps_live_file_consumers_protected(
    original: tuple[dict[str, object], OwnedState],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    kind: str,
) -> None:
    """A renamed directory's original inode still binds its referenced children."""
    request, state = original
    request["pin"] = state.allocate()
    data = state.path / "private-data"
    data.write_bytes(b"retained original")
    moved = tmp_path / "renamed-original"
    fixture = Path(__file__).with_name("output_reference_fixture.py")
    # Qualified interpreter and maintained fixture argv; no shell is involved.
    with subprocess.Popen(  # noqa: S603
        [sys.executable, "-S", str(fixture), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        child.stdin.write(json.dumps({"path": str(data), "kind": kind}) + "\n")
        child.stdin.flush()
        try:
            assert select.select([child.stdout], [], [], 5)[0]
            assert child.stdout.readline() == "ready\n"
            state.path.rename(moved)

            _scan_owned_process(
                monkeypatch=monkeypatch, tmp_path=tmp_path, pid=child.pid
            )
            observed = DockerObservation(request).dispatch()
            assert observed["complete"] is True
            assert observed["protected"]
            assert not state.path.exists()
            assert (moved / "private-data").read_bytes() == b"retained original"
        finally:
            child.stdin.write("\n")
            child.stdin.flush()
            child.wait(timeout=5)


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
    resources = native_remote.record(request["retention_resources"])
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
                pin = native_remote.record(reader.recv())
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


@pytest.fixture
def frozen_snapshot(
    original: tuple[dict[str, object], OwnedState],
) -> tuple[dict[str, object], SnapshotUpload]:
    """Allocate, upload and freeze through the maintained original producers."""
    request, state = original
    request["pin"] = state.allocate()
    snapshot_id = "e" * 32
    upload = SnapshotUpload(state.path, snapshot_id)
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
    response = Operations(
        {
            **request,
            "action": "image_development_freeze",
            "snapshot_id": snapshot_id,
            "files": list(payloads),
        }
    ).dispatch()
    request.update(
        action="image_development_retire",
        snapshot_id=snapshot_id,
        retention_snapshot=response["retention_snapshot"],
    )
    return request, upload


def _snapshot_container(source: Path) -> dict[str, object]:
    return {
        "Id": "d" * 64,
        "Name": "/unrelated",
        "Config": {"Labels": {}},
        "Mounts": [{"Type": "bind", "Source": str(source), "Destination": "/data"}],
        "HostConfig": {"Binds": [str(source) + ":/data:ro"]},
    }


def test_native_snapshot_retirement_observes_specific_snapshot_not_its_present_owner(
    frozen_snapshot: tuple[dict[str, object], SnapshotUpload],
    tmp_path: Path,
) -> None:
    """An unrelated absent bind is considered, not removed from the inventory."""
    request, upload = frozen_snapshot
    observer = DockerObservation(request)
    observer.containers = [_snapshot_container(tmp_path / "unrelated-missing-source")]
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
        observer.containers = [_snapshot_container(alias)]
    elif consumer == "missing-bind":
        observer.containers = [
            _snapshot_container(upload.path / "missing-original-member")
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
        scan = output_references.scan_local
        rounds = 0

        def new_consumer(
            matches: output_references.ReferenceMatches, _proc: Path, _system: Path
        ) -> None:
            nonlocal rounds
            rounds += 1
            if rounds == 2:
                observer.containers = [_snapshot_container(upload.path)]
            scan(matches, tmp_path / "proc", tmp_path / "sys")

        monkeypatch.setattr(native_remote, "scan_local", new_consumer)
    with pytest.raises(NativeError):
        observer.dispatch()
    assert upload.path.is_dir()
    assert upload.receipt.is_file()
    assert (upload.path / "runtime/.development-snapshot.json").is_file()


def _absent_cleanup_request(request: dict[str, object]) -> dict[str, object]:
    """Serialize the actual producer envelope before making an ordinary retry."""
    original = native_remote.record(json.loads(json.dumps(request)))
    return {
        **request,
        "action": "image_remove_state",
        "retention_original": original,
        "target_identity": None
        if request["target_kind"] == "ssh"
        else request["target_identity"],
    }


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
    cleanup = _absent_cleanup_request(request)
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
    cleanup = _absent_cleanup_request(request)
    historical = native_remote.record(cleanup["retention_original"])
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
            for key, value in native_remote.record(request["pin"]).items()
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
    observer = DockerObservation(_absent_cleanup_request(request))
    process = tmp_path / "proc/123"
    if consumer == "bind":
        alias = tmp_path / "absent-original-state-alias"
        alias.symlink_to(state.path, target_is_directory=True)
        observer.containers = [_snapshot_container(alias)]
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
        scan = output_references.scan_local

        def recreate(
            matches: output_references.ReferenceMatches, _proc: Path, _system: Path
        ) -> None:
            state.path.mkdir()
            (state.path / "foreign").write_bytes(b"preserve racing replacement")
            scan(matches, tmp_path / "proc", tmp_path / "sys")

        monkeypatch.setattr(native_remote, "scan_local", recreate)
    with pytest.raises(NativeError):
        observer.dispatch()
    if consumer == "new-state":
        assert (state.path / "foreign").read_bytes() == b"preserve racing replacement"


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
    resources = native_remote.record(request["retention_resources"])
    resources["development_snapshot"] = upload.identifier
    request["retention_resources"] = resources
    shutil.rmtree(state.path)
    before = upload.receipt.read_bytes()
    result = DockerObservation(_absent_cleanup_request(request)).dispatch()
    assert result == {"removed": True, "already_absent": True, "non_use_verified": True}
    assert upload.path.is_dir()
    assert upload.receipt.read_bytes() == before
    retained = DockerObservation({**request, "action": "retention_inspect"}).dispatch()
    assert retained["complete"] is True
    assert retained["protected"]


@pytest.fixture
def uploaded_cleanup(
    original: tuple[dict[str, object], OwnedState],
) -> tuple[dict[str, object], OwnedState, SnapshotUpload]:
    """Keep the real allocation and later real freeze as separate saved epochs."""
    request, state = original
    request.update(
        pin=state.allocate(),
        execution_mode="development",
        development_snapshot=None,
        development_mounts=[],
        retention_snapshot=None,
        local_namespace=None,
    )
    allocation = native_remote.record(json.loads(json.dumps(request)))
    upload = SnapshotUpload(state.path, "e" * 32)
    upload.begin()
    payloads = {
        ".development-snapshot.json": json.dumps(
            {
                "mode": "development",
                "snapshot": upload.identifier,
                "mounts": ["batocera_gow"],
            }
        ).encode(),
        "batocera_gow/__init__.py": b"",
    }
    upload.put(
        [
            {"name": name, "content": base64.b64encode(data).decode("ascii")}
            for name, data in payloads.items()
        ]
    )
    frozen = Operations(
        {
            **request,
            "action": "image_development_freeze",
            "snapshot_id": upload.identifier,
            "files": list(payloads),
        }
    ).dispatch()
    owner: dict[str, object] = {
        **request,
        "action": "image_remove_state",
        "target_identity": None,
        "local_root": "/etc/wolf",
        "development_snapshot": upload.identifier,
        "development_mounts": [
            {
                "source": str(upload.path / "runtime/batocera_gow"),
                "destination": "/opt/gow-full-x86/batocera_gow",
                "mode": "ro",
            }
        ],
    }
    owner["configuration"] = {
        key: owner[key]
        for key in (
            "image",
            "build_id",
            "host_root",
            "uid",
            "gid",
            "target_kind",
            "target",
            "target_identity",
            "local_namespace",
            "local_root",
            "execution_mode",
            "development_snapshot",
            "development_mounts",
        )
    }
    owner = native_remote.record(json.loads(json.dumps(owner)))
    cleanup = {
        **owner,
        "retention_original": allocation,
        "retention_upload": {
            "request": owner,
            "snapshot": frozen["retention_snapshot"],
        },
    }
    return cleanup, state, upload


def _remove_uploaded_state(state: OwnedState) -> None:
    """Simulate settled independent cleanup of only this test's original state."""
    for path in state.path.rglob("*"):
        if path.is_dir():
            path.chmod(0o700)
    shutil.rmtree(state.path)


def test_absent_cleanup_joins_original_allocation_and_later_upload_without_relabeling(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
) -> None:
    """Join saved epochs without rewriting the original allocation facts."""
    cleanup, state, _upload = uploaded_cleanup
    allocation = native_remote.record(cleanup["retention_original"])
    before = json.dumps(allocation, sort_keys=True)
    assert allocation["development_snapshot"] is None
    assert allocation["development_mounts"] == []
    _remove_uploaded_state(state)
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
    proof = native_remote.record(cleanup["retention_upload"])
    owner = native_remote.record(proof["request"])
    configuration = native_remote.record(owner["configuration"])
    snapshot = native_remote.record(proof["snapshot"])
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
        allocation = native_remote.record(cleanup["retention_original"])
        resources = native_remote.record(allocation["retention_resources"])
        resources["development_snapshot"] = "f" * 32
        allocation["retention_resources"] = resources
        cleanup["retention_original"] = allocation
    else:
        cleanup["execution_mode"] = "packaged"
    _remove_uploaded_state(state)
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
        _remove_uploaded_state(state)

        _scan_owned_process(monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid())
        with pytest.raises(NativeError, match="protected or unknown"):
            DockerObservation(cleanup).dispatch()
        assert moved.is_dir()
        assert not state.path.exists()
        retained = DockerObservation(_public_upload_request(cleanup)).dispatch()
        assert retained["complete"] is True
        assert retained["protected"]
    finally:
        os.close(descriptor)
        if moved.exists():
            for path in moved.rglob("*"):
                if path.is_dir():
                    path.chmod(0o700)
            shutil.rmtree(moved)


def _public_upload_request(cleanup: dict[str, object]) -> dict[str, object]:
    """Project only saved upload facts while keeping the original machine channel."""
    allocation = native_remote.record(cleanup["retention_original"])
    proof = native_remote.record(cleanup["retention_upload"])
    owner = native_remote.record(proof["request"])
    configuration = native_remote.record(owner["configuration"])
    resources = native_remote.record(allocation["retention_resources"])
    return {
        **allocation,
        "action": "retention_inspect",
        "run_id": allocation["case_id"],
        "development_snapshot": configuration["development_snapshot"],
        "development_mounts": configuration["development_mounts"],
        "retention_snapshot": proof["snapshot"],
        "retention_resources": {
            **resources,
            "development_snapshot": configuration["development_snapshot"],
        },
        "retention_original": allocation,
        "retention_upload": proof,
    }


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
    request = _public_upload_request(cleanup)
    original = native_remote.record(request["retention_original"])
    before = json.dumps(original, sort_keys=True)
    assert request["local_root"] == str(state.root)
    proof = native_remote.record(request["retention_upload"])
    owner = native_remote.record(proof["request"])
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
            _remove_uploaded_state(state)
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
    request = _public_upload_request(cleanup)
    proof = native_remote.record(request["retention_upload"])
    owner = native_remote.record(proof["request"])
    configuration = native_remote.record(owner["configuration"])
    snapshot = native_remote.record(proof["snapshot"])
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
        resources = native_remote.record(request["retention_resources"])
        resources["containers"] = ["f" * 64]
        request["retention_resources"] = resources
    else:
        request["uid"] = 65534
    _remove_uploaded_state(state)
    with pytest.raises(NativeError):
        DockerObservation(request).dispatch()


@pytest.fixture
def intermediate_upload_cleanup(
    uploaded_cleanup: tuple[dict[str, object], OwnedState, SnapshotUpload],
) -> tuple[dict[str, object], OwnedState, SnapshotUpload]:
    """Mirror the real freeze-pin checkpoint before configuration advancement."""
    cleanup, state, upload = uploaded_cleanup
    allocation = native_remote.record(cleanup["retention_original"])
    proof = native_remote.record(cleanup["retention_upload"])
    captured = native_remote.record(json.loads(json.dumps(proof["snapshot"])))
    intermediate = {**allocation, "retention_snapshot": captured}
    assert intermediate["development_snapshot"] is None
    assert intermediate["development_mounts"] == []
    assert (
        native_remote.record(intermediate["retention_resources"])[
            "development_snapshot"
        ]
        is None
    )
    assert captured == proof["snapshot"]
    return {**cleanup, "retention_original": intermediate}, state, upload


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
    allocation = native_remote.record(cleanup["retention_original"])
    freeze = native_remote.record(allocation["retention_snapshot"])
    if captured == "absent":
        allocation["retention_snapshot"] = None
    elif captured == "foreign-id":
        allocation["retention_snapshot"] = {**freeze, "snapshot": "f" * 32}
    elif captured in {"foreign-inode", "foreign-owner"}:
        pin = native_remote.sequence(freeze["pin"])
        if captured == "foreign-inode":
            pin[1] = native_remote.text_number(pin[1]) + 1
        else:
            pin[3] = os.geteuid() + 1
        allocation["retention_snapshot"] = {**freeze, "pin": pin}
    cleanup["retention_original"] = allocation
    request = _public_upload_request(cleanup) if public else cleanup
    before = json.dumps(allocation, sort_keys=True)
    _remove_uploaded_state(state)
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
        _remove_uploaded_state(state)

        _scan_owned_process(monkeypatch=monkeypatch, tmp_path=tmp_path, pid=os.getpid())
        with pytest.raises(NativeError, match="protected or unknown"):
            DockerObservation(cleanup).dispatch()
        observed = DockerObservation(_public_upload_request(cleanup)).dispatch()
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


def _actor_probe(
    process: Path, data: Path, ready: str, actor: str
) -> tuple[Path, Path]:
    """Locate the actual ready actor's owned descriptor before releasing it."""
    if actor == "thread":
        task = json.loads(ready)
        subject = process / "task" / str(task["tid"])
        probe = subject / "fd" / str(task["fd"])
    else:
        assert ready == "ready\n"
        subject = process
        descriptors = tuple((process / "fd").iterdir())
        probe = next(path for path in descriptors if path.readlink() == data)
    return subject, probe


@pytest.mark.parametrize("actor", ["process", "thread"])
def test_proc_esrch_is_discharged_only_after_actual_actor_disappearance(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    actor: str,
) -> None:
    """A bounded real actor exits at the inode probe, not an invented empty scan."""
    request, state = original
    data = tmp_path / "unrelated-data"
    data.write_bytes(b"held by the original actor")
    fixture = Path(__file__).with_name("output_reference_fixture.py")
    # Qualified interpreter and maintained fixture argv; no shell is involved.
    with subprocess.Popen(  # noqa: S603
        [sys.executable, "-S", str(fixture), "hold"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as child:
        assert child.stdin is not None
        assert child.stdout is not None
        stdin, stdout = child.stdin, child.stdout
        child.stdin.write(
            json.dumps(
                {"path": str(data), "kind": "thread" if actor == "thread" else "open"}
            )
            + "\n"
        )
        child.stdin.flush()
        assert select.select([child.stdout], [], [], 5)[0]
        ready = child.stdout.readline()
        proc = tmp_path / "proc"
        process = proc / str(child.pid)
        process.symlink_to(Path("/proc") / str(child.pid), target_is_directory=True)
        subject, probe = _actor_probe(
            process=process, data=data, ready=ready, actor=actor
        )
        stat_path = Path.stat
        faults: list[str] = []

        def vanished_stat(
            path: Path, *, follow_symlinks: bool = True
        ) -> os.stat_result:
            if path == probe and not faults:
                stdin.write("\n")
                stdin.flush()
                if actor == "thread":
                    assert select.select([stdout], [], [], 5)[0]
                    assert stdout.readline() == "thread-exited\n"
                    assert child.poll() is None
                else:
                    assert child.wait(timeout=5) == 0
                assert not subject.exists()
                faults.append(str(path))
                raise ProcessLookupError(
                    errno.ESRCH, "private vanished proc actor", str(path)
                )
            return stat_path(path, follow_symlinks=follow_symlinks)

        monkeypatch.setattr(Path, "stat", vanished_stat)
        try:
            observed = DockerObservation(request).dispatch()
            assert faults == [str(probe)]
            assert observed["complete"] is True, observed
            assert observed["protected"] == []
            events = native_remote.sequence(observed["visibility_events"])
            assert any(
                native_remote.record(event).get("error_class") == "ProcessLookupError"
                and native_remote.record(event).get("errno") == errno.ESRCH
                and native_remote.record(event).get("path") == str(probe)
                and native_remote.record(event).get("disposition") == "disappeared"
                for event in events
            )
            assert not state.path.exists()
        finally:
            if child.poll() is None:
                child.stdin.write("\n")
                child.stdin.flush()
                child.wait(timeout=5)


@pytest.mark.parametrize("probe_kind", ["link-inode", "actor-root", "descriptor"])
@pytest.mark.parametrize(
    "lifetime", ["gone", "live", "replacement", "permission", "io-error"]
)
def test_proc_inode_failures_keep_live_replaced_and_unreadable_actors_unknown(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    probe_kind: str,
    lifetime: str,
) -> None:
    """Only this observed actor's disappearance can discharge its failed probe."""
    request, state = original
    process = tmp_path / "proc/123"
    if probe_kind == "link-inode":
        probe = process / "cwd"
    elif probe_kind == "actor-root":
        probe = process / "root" / tmp_path.relative_to("/")
    else:
        data = tmp_path / "unrelated-data"
        data.write_bytes(b"an actual descriptor target")
        probe = process / "fd/8"
        probe.symlink_to(data)
    stat_path = Path.stat
    faults: list[str] = []
    error_number = {"permission": errno.EACCES, "io-error": errno.EIO}.get(
        lifetime, errno.ESRCH
    )

    def failed_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == probe and not faults:
            faults.append(str(path))
            if lifetime in {"gone", "permission"}:
                shutil.rmtree(process)
            elif lifetime == "replacement":
                previous = tmp_path / "previous-process"
                process.rename(previous)
                shutil.copytree(previous, process, symlinks=True)
                (process / "stat").write_text(
                    "123 (replacement) S " + "0 " * 18 + "2\n", encoding="ascii"
                )
            raise OSError(error_number, "private actual inode failure", str(path))
        return stat_path(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", failed_stat)
    observed = DockerObservation(request).dispatch()
    assert faults == [str(probe)]
    assert observed["complete"] is (lifetime == "gone"), observed
    if lifetime == "gone":
        assert observed["protected"] == []
        facts = native_remote.record(
            native_remote.sequence(observed["visibility_events"])[0]
        )
    else:
        assert observed["protected"]
        facts = native_remote.record(observed["visibility_error"])
    assert facts["operation"] == f"reference inode visibility (errno {error_number})"
    assert facts["error_class"] == {
        "permission": "PermissionError",
        "io-error": "OSError",
    }.get(lifetime, "ProcessLookupError")
    assert facts["errno"] == error_number
    assert facts["filename"] == str(probe)
    assert facts["path"] == str(probe)
    assert facts["strerror"] == "private actual inode failure"
    assert facts["process"] == str(process)
    assert facts["original_identity"] is not None
    assert not state.path.exists()
    assert str(probe) not in str(observed["protected"])


def test_nonproc_inode_esrch_remains_unknown_with_original_private_facts(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ESRCH on a container bind's host filesystem is not process disappearance."""
    request, _state = original
    source = tmp_path / "unrelated-bind"
    source.mkdir()
    monkeypatch.setattr(
        DockerObservation,
        "containers",
        [
            {
                "Id": "d" * 64,
                "Name": "/unrelated",
                "Config": {"Labels": {}},
                "Mounts": [{"Type": "bind", "Source": str(source)}],
                "HostConfig": {"Binds": []},
            }
        ],
    )
    stat_path = Path.stat

    def failed_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path == source:
            raise ProcessLookupError(
                errno.ESRCH, "private backing filesystem failure", str(path)
            )
        return stat_path(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", failed_stat)
    observed = DockerObservation(request).dispatch()
    assert observed["complete"] is False
    assert observed["protected"]
    facts = native_remote.record(observed["visibility_error"])
    assert facts["path"] == str(source)
    assert facts["filename"] == str(source)
    assert facts["error_class"] == "ProcessLookupError"
    assert facts["errno"] == errno.ESRCH
    assert "process" not in facts
    assert str(source) not in str(observed["protected"])


@pytest.mark.parametrize("lifetime", ["gone", "live", "replacement", "permission"])
def test_shared_process_namespace_failure_uses_the_same_guarded_proc_lifetime(
    original: tuple[dict[str, object], OwnedState],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    lifetime: str,
) -> None:
    """A qualified shared binding does not exempt unknown or replaced actors."""
    request, state = original
    request["api_socket"] = "/unqueried-fixture-api.sock"
    shared_id = "e" * 64
    resources = native_remote.record(request["retention_resources"])
    resources["shared_container"] = shared_id
    request["retention_resources"] = resources
    monkeypatch.setattr(
        DockerObservation,
        "containers",
        [
            {
                "Id": shared_id,
                "Name": "/shared",
                "Config": {"Labels": {}},
                "State": {"Pid": os.getpid(), "Running": True},
                "Mounts": [
                    {
                        "Type": "bind",
                        "Source": str(state.root),
                        "Destination": str(state.root),
                        "RW": True,
                    }
                ],
                "HostConfig": {"Binds": []},
            }
        ],
    )
    process = tmp_path / "proc/123"
    (process / "ns").mkdir()
    (process / "ns/mnt").symlink_to(Path("/proc/self/ns/mnt").readlink())
    probe = process / "ns/mnt"
    original_text = Path.read_text
    original_link = os.readlink
    faults: list[str] = []
    number = errno.EACCES if lifetime == "permission" else errno.ESRCH

    def read_text(
        path: Path, encoding: str | None = None, errors: str | None = None
    ) -> str:
        if path == Path("/proc/self/mountinfo"):
            return "1 0 8:1 / / rw - ext4 /dev/root rw\n"
        if path == Path("/proc") / str(os.getpid()) / "mountinfo":
            return f"2 1 8:1 {state.root} {state.root} rw - ext4 /dev/root rw\n"
        return original_text(path, encoding=encoding, errors=errors)

    def readlink(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes],
        *,
        dir_fd: int | None = None,
    ) -> str | bytes:
        if path == probe and not faults:
            faults.append(str(probe))
            if lifetime in {"gone", "permission"}:
                shutil.rmtree(process)
            elif lifetime == "replacement":
                (process / "stat").write_text(
                    "123 (replacement) S " + "0 " * 18 + "2\n", encoding="ascii"
                )
            raise OSError(number, "private namespace query failure", str(probe))
        value = os.fspath(path)
        if isinstance(value, bytes):
            return original_link(value, dir_fd=dir_fd)
        return original_link(value, dir_fd=dir_fd)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(os, "readlink", readlink)
    observed = DockerObservation(request).dispatch()
    assert faults == [str(probe)]
    assert observed["complete"] is (lifetime == "gone"), observed
    if lifetime == "gone":
        facts = native_remote.record(
            native_remote.sequence(observed["visibility_events"])[0]
        )
    else:
        assert observed["protected"]
        facts = native_remote.record(observed["visibility_error"])
    assert facts["operation"] == f"shared process visibility (errno {number})"
    assert facts["path"] == str(probe)
    assert facts["errno"] == number
    assert facts["process"] == str(process)
