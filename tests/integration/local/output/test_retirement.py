"""Preserve original output lifecycle behavior with disposable owned payloads."""

import errno
import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.host.output.records import atomic_record, read_record
from tests.integration.local.cleanup.manual_fixtures import tree
from tests.integration.local.output.retention_fixtures import (
    attempt,
    payloads,
    retention,
)


def test_preflight_pins_exact_historical_build_and_overlapping_inputs(
    tmp_path: Path,
) -> None:
    """Protect selected build layers, nested inputs and input directories."""
    owner = retention(tmp_path)
    historical, selected = attempt(owner, release="44")
    current, newer = attempt(owner, release="44")
    other, _manifest = attempt(owner, release="44")
    staging = other / "packaging-tiny/staging"
    staging.mkdir()
    runtime = staging / "runtime.json"
    runtime.write_bytes(b"selected runtime")
    bridge_attempt = owner.attempt()
    bridge = bridge_attempt / "bridge.tar"
    bridge.write_bytes(b"selected bridge")
    with owner.locked():
        owner.promotion.promote(historical, selected)
        owner.promotion.promote(current, newer)
        manifest = read_record(historical / "build-manifest.json")
        relative = (historical / "packaging-tiny/project.tar").relative_to(owner.output)
        assert (
            payloads(owner.preview())[relative.as_posix()]["disposition"] == "eligible"
        )
        result = owner.settle(
            selected_build=manifest, protected_paths=(runtime, bridge_attempt)
        )
    assert result["status"] == "complete"
    expected = b"tiny owned payload"
    for name in ("project.tar", "dependency.tar", "compiled.tar"):
        assert (historical / "packaging-tiny" / name).read_bytes() == expected
        assert (current / "packaging-tiny" / name).read_bytes() == expected
        assert not (other / "packaging-tiny" / name).exists()
    assert runtime.read_bytes() == b"selected runtime"
    assert bridge.read_bytes() == b"selected bridge"


def test_selected_apply_leaves_unknown_files_and_commits_intent_before_payload_deletion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Owned allowlisted bytes retire only after durable intent; foreign bytes stay."""
    owner = retention(tmp_path)
    directory, _manifest = attempt(owner, release="44")
    payload = directory / "packaging-tiny"
    unknown = payload / "operator.tar"
    unknown.write_bytes(b"operator bytes")
    original = Path.unlink

    def unlink(path: Path, *, missing_ok: bool = False) -> None:
        if path == payload / "project.tar":
            intent = json.loads(
                (payload / "payload-retirement-intent.json").read_bytes()
            )
            assert str(path.relative_to(owner.output)) in intent["payloads"]
        original(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    with owner.locked():
        result = owner.settle()
    assert result["status"] == "complete"
    assert not (payload / "project.tar").exists()
    assert unknown.read_bytes() == b"operator bytes"
    assert (payload / "artifact-availability.json").is_file()


def test_partial_directory_deletion_keeps_payload_availability_truthful(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Partial removal remains deferred with actual remaining availability."""
    owner = retention(tmp_path)
    directory, _manifest = attempt(owner, release="44")
    path = directory / "packaging-tiny/staging"
    path.mkdir()
    (path / "first").write_bytes(b"first")
    (path / "second").write_bytes(b"second")
    original = shutil.rmtree

    def interrupt(target: Path) -> None:
        if target == path:
            (target / "first").unlink()
            raise OSError(errno.EIO, "fixture partial directory deletion")
        original(target)

    monkeypatch.setattr(shutil, "rmtree", interrupt)
    with owner.locked():
        result = owner.settle()
    assert result["status"] == "deferred"
    assert payloads(result)[str(path.relative_to(owner.output))]["available"] is True
    assert path.is_dir()
    assert not (path / "first").exists()
    assert (path / "second").read_bytes() == b"second"
    assert (path.parent / "payload-retirement-intent.json").exists()


@pytest.mark.parametrize(
    "name", ["build-manifest.json", "images", "selections", "dependencies"]
)
def test_preview_refuses_redirected_owner_records_without_creating_lock(
    tmp_path: Path, name: str
) -> None:
    """Preview refuses redirected owner metadata without allocating a build lock."""
    owner = retention(tmp_path)
    foreign = tmp_path / "operator-directory"
    foreign.mkdir()
    (owner.output / name).symlink_to(foreign, target_is_directory=True)
    before = tree(tmp_path)
    with pytest.raises(ValueError, match="symlink"):
        owner.preview()
    assert tree(tmp_path) == before
    assert not (owner.output / ".build.lock").exists()


def test_interrupted_delete_absence_requires_explicit_fresh_reconciliation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Preview cannot turn vanished payloads into completed retirement."""
    owner = retention(tmp_path)
    directory, _manifest = attempt(owner, release="44")
    path = directory / "packaging-tiny/dependency.tar"
    original = Path.unlink

    def interrupt(target: Path, *, missing_ok: bool = False) -> None:
        original(target, missing_ok=missing_ok)
        if target == path:
            raise OSError(errno.EIO, "fixture interrupted after unlink")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", interrupt)
        with owner.locked():
            assert owner.settle()["status"] == "deferred"
    relative = str(path.relative_to(owner.output))
    before = tree(tmp_path)
    assert payloads(owner.preview())[relative]["disposition"] == "incomplete-retirement"
    assert tree(tmp_path) == before
    with owner.locked():
        result = owner.settle()
    assert result["status"] == "complete"
    assert payloads(result)[relative]["disposition"] == "absent"


@pytest.mark.parametrize(
    "name", ["payload-retirement-intent.json", "payload-retirement-outcome.json"]
)
@pytest.mark.parametrize(
    "invalid",
    [
        {"schema": 2, "payloads": {}},
        {"schema": 1, "payloads": []},
        {"schema": 1, "payloads": {"invalid": {}}},
    ],
)
def test_invalid_retirement_records_refuse_before_payload_mutation(
    tmp_path: Path, name: str, invalid: dict[str, object]
) -> None:
    """Corrupt intent or outcomes cannot authorize deletion or be overwritten."""
    owner = retention(tmp_path)
    directory, _manifest = attempt(owner, release="44")
    atomic_record(directory / "packaging-tiny" / name, invalid)
    before = tree(tmp_path)
    with pytest.raises(ValueError, match="retirement"):
        owner.preview()
    assert tree(tmp_path) == before
    with owner.locked(), pytest.raises(ValueError, match="retirement"):
        owner.settle()
    assert (
        directory / "packaging-tiny/project.tar"
    ).read_bytes() == b"tiny owned payload"


def test_absent_directory_after_interrupted_delete_is_reconciled_explicitly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A vanished directory retains incomplete intent until a fresh apply."""
    owner = retention(tmp_path)
    directory, _manifest = attempt(owner, release="44")
    target = directory / "packaging-tiny/staging"
    target.mkdir()
    original = shutil.rmtree

    def interrupt(path: Path) -> None:
        original(path)
        if path == target:
            raise OSError(errno.EIO, "fixture directory vanished before outcome")

    with monkeypatch.context() as patch:
        patch.setattr(shutil, "rmtree", interrupt)
        with owner.locked():
            assert owner.settle()["status"] == "deferred"
    relative = target.relative_to(owner.output).as_posix()
    assert payloads(owner.preview())[relative]["disposition"] == "incomplete-retirement"
    with owner.locked():
        assert payloads(owner.settle())[relative]["disposition"] == "absent"


def test_failed_intent_durability_is_recommitted_before_later_unlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An existing intent from a failed fsync does not bypass a later write."""
    owner = retention(tmp_path)
    directory, _manifest = attempt(owner, release="44")
    payload = directory / "packaging-tiny"
    intent = payload / "payload-retirement-intent.json"
    original = Path.replace

    def interrupt(path: Path, target: Path | str) -> Path:
        result = original(path, target)
        if Path(target) == intent:
            raise OSError(errno.EIO, "fixture intent durability failed")
        return result

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt)
        with owner.locked():
            assert owner.settle()["status"] == "deferred"
    assert (payload / "dependency.tar").exists()
    before = read_record(intent)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt)
        with owner.locked():
            assert owner.settle()["status"] == "deferred"
    assert (payload / "dependency.tar").exists()
    assert read_record(intent) == before
