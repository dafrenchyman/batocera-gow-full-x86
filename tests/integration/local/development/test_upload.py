"""Test upload."""

import base64
import json
from pathlib import Path

import pytest

from batocera_gow.host.development.remote import SnapshotUpload, admit_snapshot_mounts
from tests.integration.local.development.snapshot_fixtures import snapshot
from tests.integration.local.output.reference_fixtures import (
    container as reference_container,
)
from tests.integration.local.output.reference_fixtures import (
    scanner as reference_scanner,
)
from tests.integration.local.output.reference_fixtures import synthetic_proc


def test_structured_upload_freezes_before_use_and_protects_stopped_consumer(
    tmp_path: Path,
) -> None:
    """Require complete freezing and retain source used by a stopped consumer."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    identifier = "c" * 32
    upload = SnapshotUpload(home, identifier)
    allocated = upload.begin()
    marker = json.dumps({"snapshot": identifier, "mode": "development"}).encode()
    upload.put(
        [
            {
                "name": ".development-snapshot.json",
                "content": base64.b64encode(marker).decode(),
            },
            {
                "name": "batocera_gow/runtime/scenario.py",
                "content": base64.b64encode(b"changed scenario").decode(),
            },
        ]
    )
    with pytest.raises(ValueError, match="incomplete"):
        upload.freeze([".development-snapshot.json"])
    frozen = upload.freeze(
        [".development-snapshot.json", "batocera_gow/runtime/scenario.py"]
    )
    assert frozen["frozen"] is True
    assert Path(str(allocated["path"])).stat().st_mode & 0o222 == 0
    with pytest.raises(ValueError, match="frozen"):
        upload.put([])
    with pytest.raises(ValueError, match="references"):
        upload.retire(
            [
                {
                    "State": {"Running": False},
                    "Mounts": [
                        {
                            "Type": "bind",
                            "Source": str(allocated["path"]) + "/batocera_gow",
                        }
                    ],
                }
            ]
        )
    assert upload.retire([])["non_use_verified"] is True


@pytest.mark.parametrize(
    "name", ["../escape", "/absolute", "one/../../escape", "one//two"]
)
def test_structured_upload_refuses_escape_paths(tmp_path: Path, name: str) -> None:
    """Reject noncanonical paths before writing upload bytes."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, "d" * 32)
    upload.begin()
    with pytest.raises(ValueError, match="path"):
        upload.put([{"name": name, "content": base64.b64encode(b"payload").decode()}])
    assert not (tmp_path / "escape").exists()
    upload.retire([])


def test_frozen_server_upload_admits_only_its_complete_generated_mount_set(
    source: Path,
    installed: Path,
    tmp_path: Path,
) -> None:
    """Admit exactly the complete generated mount set after freezing."""
    parent = tmp_path / "runs"
    parent.mkdir(mode=0o700)
    owned = snapshot(source, installed, parent)
    host_root = tmp_path / "target"
    home = host_root / "test-runs/case"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, owned.identifier)
    allocated = upload.begin()
    names: list[str] = []
    for path in sorted((owned.path / "runtime").rglob("*")):
        if path.is_file():
            name = path.relative_to(owned.path / "runtime").as_posix()
            upload.put(
                [
                    {
                        "name": name,
                        "content": base64.b64encode(path.read_bytes()).decode(),
                        "executable": bool(path.stat().st_mode & 0o111),
                    }
                ]
            )
            names.append(name)
    mounts = owned.mounts(str(allocated["path"]))
    with pytest.raises(ValueError, match="not frozen"):
        admit_snapshot_mounts(
            host_root=host_root,
            mode="development",
            identifier=owned.identifier,
            mounts=mounts,
        )
    upload.freeze(names)
    assert (
        admit_snapshot_mounts(
            host_root=host_root,
            mode="development",
            identifier=owned.identifier,
            mounts=mounts,
        )
        == mounts
    )
    with pytest.raises(ValueError, match="complete frozen snapshot"):
        admit_snapshot_mounts(
            host_root=host_root,
            mode="development",
            identifier=owned.identifier,
            mounts=mounts[:-1],
        )
    with pytest.raises(ValueError, match="Packaged"):
        admit_snapshot_mounts(
            host_root=host_root,
            mode="packaged",
            identifier=owned.identifier,
            mounts=mounts,
        )
    upload.retire([])
    owned.retire(consumers=[], visibility_complete=True)


@pytest.mark.parametrize(
    "condition",
    [
        "unrelated-missing",
        "live-alias",
        "deleted-alias",
        "incomplete",
        "late-consumer",
    ],
)
def test_uploaded_snapshot_full_observer_preserves_uncertain_and_late_consumers(
    tmp_path: Path,
    condition: str,
) -> None:
    """Full kernel/Docker visibility distinguishes absence from lost aliases."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, "e" * 32)
    upload.begin()
    marker = json.dumps({"snapshot": "e" * 32, "mode": "development"}).encode()
    upload.put(
        [
            {
                "name": ".development-snapshot.json",
                "content": base64.b64encode(marker).decode(),
            },
            {
                "name": "source.py",
                "content": base64.b64encode(b"owned source\n").decode(),
            },
        ]
    )
    upload.freeze([".development-snapshot.json", "source.py"])
    proc, system = synthetic_proc(tmp_path)
    source = tmp_path / "unrelated" / "absent"
    alias = tmp_path / "alias"
    if condition in ("live-alias", "deleted-alias"):
        alias.symlink_to(upload.path / "runtime", target_is_directory=True)
        source = alias
        if condition == "deleted-alias":
            alias.unlink()
            (proc / "123/fd/4").symlink_to(upload.path / "runtime")
    elif condition == "incomplete":
        (proc / "123/maps").unlink()
    containers = [
        reference_container(
            mounts=[{"Type": "bind", "Source": str(source)}],
            binds=[str(source) + ":/source:ro"],
        )
    ]
    observer = reference_scanner(tmp_path, proc, system, containers)

    def check_nonuse() -> None:
        if observer.protected([upload.path]):
            message = "Snapshot consumer or incomplete visibility"
            raise ValueError(message)
        if condition == "late-consumer":
            (proc / "123/fd/4").symlink_to(upload.path / "runtime")

    if condition == "unrelated-missing":
        assert upload.retire(containers, check_nonuse=check_nonuse)["removed"] is True
        assert not upload.path.exists()
    else:
        with pytest.raises(ValueError, match="consumer or incomplete"):
            upload.retire(containers, check_nonuse=check_nonuse)
        assert (upload.path / "runtime/source.py").read_bytes() == b"owned source\n"


def test_failed_actual_batch_write_cannot_be_reused_or_frozen(tmp_path: Path) -> None:
    """A partial upload cannot be reused or frozen after a write failure."""
    home = tmp_path / "owned-home"
    (home / ".native-control").mkdir(parents=True, mode=0o700)
    upload = SnapshotUpload(home, "f" * 32)
    allocated = upload.begin()
    runtime = Path(str(allocated["path"]))
    (runtime / "blocked.py").mkdir()
    with pytest.raises(FileExistsError):
        upload.put(
            [
                {
                    "name": "first.py",
                    "content": base64.b64encode(b"first bounded bytes").decode(),
                },
                {
                    "name": "blocked.py",
                    "content": base64.b64encode(b"second bounded bytes").decode(),
                },
            ]
        )
    assert (runtime / "first.py").read_bytes() == b"first bounded bytes"
    with pytest.raises(ValueError, match="unsettled"):
        upload.put([])
    with pytest.raises(ValueError, match="unsettled"):
        upload.freeze([])
    assert upload.retire([])["non_use_verified"] is True
