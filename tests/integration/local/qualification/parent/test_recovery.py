"""Recover original parent capabilities without rerunning native work."""

import base64
import fcntl
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

from batocera_gow.common.records import record, sequence
from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.context import RunContext
from batocera_gow.host.native.recovery.operation import reconcile_run
from batocera_gow.host.native_request import exchange
from batocera_gow.host.qualification.parent import files as parent_files
from batocera_gow.host.qualification.parent import recovery as remote
from batocera_gow.host.qualification.parent.contracts import QUERY_BYTES
from batocera_gow.host.qualification.parent.process import ParentOperationError
from batocera_gow.host.qualification.parent_checks import ParentInputChecks

from .remote_fixtures import (
    FIXTURE,
    ParentRecoveryTransport,
    configure_driver,
    operations,
    retained_request,
)


def test_saved_parent_collect_and_cleanup_use_original_capability_without_rerun(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fresh process can retain original evidence and remove only its unused root."""
    request = retained_request(tmp_path, monkeypatch)
    root = Path(str(request["retained_remote_root"]))
    foreign = tmp_path / "driver.json"
    foreign.write_text(
        json.dumps(
            {
                "Id": "a" * 64,
                "Mounts": [{"Type": "bind", "Source": str(tmp_path / "unrelated")}],
                "Config": {"Env": ["UNRELATED=" + "x" * (QUERY_BYTES + 1)]},
            }
        ),
        encoding="utf-8",
    )
    before = operations(tmp_path)
    try:
        collected = remote.recover({**request, "operation": "collect"})
        assert collected["retained_remote_root"] == str(root)
        assert (
            base64.b64decode(str(record(collected["files"])["pytest.stdout"]))
            == b"existing-private-proof"
        )
        assert root.exists()
        cleaned = remote.recover({**request, "operation": "cleanup"})
        assert cleaned["cleanup_complete"] is True
        assert cleaned["retained_remote_root"] is None
        assert cleaned["files"] == collected["files"]
        assert not root.exists()
        assert foreign.exists()
        assert all(
            operation[0] not in ("run", "exec", "create", "start")
            for operation in operations(tmp_path)[len(before) :]
        )
    finally:
        if root.exists():
            shutil.rmtree(root)


def test_saved_parent_cleanup_stops_freshly_admitted_orphan_before_removing_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stop only the freshly admitted actor named by the original receipt."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    try:
        monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", "normal")
        with pytest.raises(ParentOperationError):
            remote.recover({**request, "operation": "collect"})
        assert (tmp_path / "driver.json").exists()
        assert root.exists()
        cleaned = remote.recover({**request, "operation": "cleanup"})
        assert cleaned["cleanup_complete"] is True
        assert not (tmp_path / "driver.json").exists()
        assert not root.exists()
        assert (
            base64.b64decode(str(record(cleaned["files"])["pytest.stderr"]))
            == b"private-unmatched\x00\xff\n"
        )
    finally:
        if root.exists():
            shutil.rmtree(root)


@pytest.mark.parametrize("late_failure", [False, True])
def test_saved_parent_cleanup_collects_finalizer_bytes_before_removal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    late_failure: bool,
) -> None:
    """Real stop-time writes are retained, or their failed collection keeps the root."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    try:
        monkeypatch.setenv(
            "PARENT_REMOTE_FIXTURE_MODE",
            "late-overflow" if late_failure else "late-evidence",
        )
        if late_failure:
            monkeypatch.setattr(parent_files, "MAX_BYTES", 4096)
            with pytest.raises(ParentOperationError) as caught:
                remote.recover({**request, "operation": "cleanup"})
            assert root.is_dir()
            assert not (tmp_path / "driver.json").exists()
            assert (
                record(caught.value.facts["original_failure"])["class"] == "ValueError"
            )
            assert (root / "evidence/cases/case/consumer.stderr").stat().st_size == 8192
        else:
            result = remote.recover({**request, "operation": "cleanup"})
            retained = record(result["files"])
            assert (
                base64.b64decode(str(retained["cases/case/consumer.stdout"]))
                == b"after-consumer-exit\x00\xff\n"
            )
            assert (
                base64.b64decode(str(retained["cases/case/consumer.stderr"]))
                == b"late-unmatched-error\xff\n"
            )
            cleanup = json.loads(
                base64.b64decode(str(retained["cases/case/consumer-cleanup.json"]))
            )
            assert cleanup["finalizer"] == "settled"
            assert not root.exists()
    finally:
        if root.exists():
            shutil.rmtree(root)


def test_foreground_cleanup_reconciles_retained_root_after_child_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A real publication collision can settle actors but still leave owned evidence."""
    request = configure_driver(tmp_path, monkeypatch, "collision")
    observed = exchange(
        command=[sys.executable, str(FIXTURE), "retained", str(tmp_path / "docker")],
        payload=json.dumps(request).encode(),
        timeout=5,
    )
    response = record(record(json.loads(observed.stdout))["private_failure"])
    assert response["cleanup_complete"] is True
    root = Path(str(response["retained_remote_root"]))
    native = ParentRecoveryTransport()
    try:
        with Artifacts(tmp_path / "history", uuid.uuid4().hex) as artifacts:
            parent_id = uuid.uuid4().hex
            context = RunContext(
                artifacts,
                {
                    "target": "fixture",
                    "host_root": str(tmp_path),
                    "target_kind": "ssh",
                    "target_identity": None,
                    "parent_case_directories": [parent_id],
                },
            )
            with Artifacts(artifacts.path, parent_id, parent=artifacts) as parent:
                parent.put(
                    "parent-input-launch.json",
                    json.dumps(
                        {key: request[key] for key in ("owner", "image", "build_id")}
                    ).encode(),
                )
                ParentInputChecks.retain_remote_response(parent, response)
            context.settled("interrupted", cleanup_complete=False)
            result = reconcile_run(
                directory=artifacts.path,
                operation="cleanup",
                transport=native,
                parent_transport=native,
                target="fixture",
                authorized_target="fixture",
                host_root=str(tmp_path),
                authorized_root=str(tmp_path),
                enabled=True,
            )
        assert result["status"] == "completed"
        resources = sequence(result["resources"])
        assert len(resources) == 1
        assert record(resources[0])["status"] == "cleaned"
        assert not root.exists()
        retained = list(Path(str(result["artifact_directory"])).rglob("pytest.stderr"))
        assert len(retained) == 1
        assert retained[0].read_bytes() == b"private-unmatched\x00\xff\n"
    finally:
        if root.exists():
            shutil.rmtree(root)


@pytest.mark.parametrize("damage", ["token", "root-inode", "lock", "live-creator"])
def test_saved_parent_root_authority_refuses_substitution_or_concurrent_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    """A saved path or owner string alone never authorizes state removal."""
    request = retained_request(tmp_path, monkeypatch)
    root = Path(str(request["retained_remote_root"]))
    original = root.with_name(root.name + "-original")
    lock: int | None = None
    try:
        if damage == "token":
            request["root_pin"] = {**record(request["root_pin"]), "token": "0" * 64}
        elif damage == "root-inode":
            root.rename(original)
            root.mkdir(mode=0o700)
            (root / "foreign.json").write_bytes(b"unrelated-private-data")
        elif damage == "lock":
            lock = os.open(root / ".parent-lock", os.O_RDWR)
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            pin = {**record(request["root_pin"]), "creator_pid": os.getpid()}
            pin["creator_start"] = (
                (Path("/proc") / str(os.getpid()) / "stat")
                .read_text(encoding="utf-8")
                .rsplit(")", 1)[1]
                .split()[19]
            )
            request["root_pin"] = pin
            (root / ".parent-owner.json").write_text(json.dumps(pin), encoding="utf-8")
        with pytest.raises((OSError, ValueError, RuntimeError)):
            remote.recover({**request, "operation": "cleanup"})
        assert root.exists()
        if damage == "root-inode":
            assert (root / "foreign.json").read_bytes() == b"unrelated-private-data"
    finally:
        if lock is not None:
            os.close(lock)
        shutil.rmtree(root)
        if original.exists():
            shutil.rmtree(original)


def test_saved_parent_cleanup_preserves_foreign_container_and_its_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mounted root cannot authorize stopping an unrecorded actor."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    try:
        state_path = tmp_path / "driver.json"
        state = json.loads(state_path.read_bytes())
        state.update(Id="d" * 64, Name="/foreign-container")
        state_path.write_text(json.dumps(state), encoding="utf-8")
        monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", "normal")
        before = operations(tmp_path)
        with pytest.raises(ParentOperationError):
            remote.recover({**request, "operation": "cleanup"})
        assert json.loads(state_path.read_bytes())["Id"] == "d" * 64
        assert root.exists()
        assert all(
            operation[0] not in ("stop", "rm", "run")
            for operation in operations(tmp_path)[len(before) :]
        )
    finally:
        shutil.rmtree(root)


def test_saved_parent_escaping_evidence_cannot_leak_bytes_or_prevent_owned_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse replaced evidence while still dispatching exact owned cleanup."""
    request = retained_request(tmp_path, monkeypatch, mode="orphan")
    root = Path(str(request["retained_remote_root"]))
    foreign = tmp_path / "foreign-evidence"
    foreign.mkdir()
    secret = foreign / "operator.json"
    secret.write_bytes(b'{"private":"unrelated operator bytes"}')
    try:
        (root / "evidence").rename(root / "original-evidence")
        (root / "evidence").symlink_to(foreign, target_is_directory=True)
        monkeypatch.setenv("PARENT_REMOTE_FIXTURE_MODE", "normal")
        with pytest.raises(ParentOperationError) as caught:
            remote.recover({**request, "operation": "cleanup"})
        assert isinstance(caught.value.__cause__, OSError)
        assert caught.value.facts["files"] == {}
        assert caught.value.facts["cleanup_complete"] is False
        assert root.exists()
        assert not (tmp_path / "driver.json").exists()
        assert secret.read_bytes() == b'{"private":"unrelated operator bytes"}'
        assert ["stop", "--time", "2", "c" * 64] in operations(tmp_path)
    finally:
        shutil.rmtree(root)
