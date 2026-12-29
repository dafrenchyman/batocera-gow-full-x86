"""Preserve original output lifecycle behavior with disposable owned payloads."""

import errno
import json
from pathlib import Path

import pytest

from batocera_gow.host.output.records import atomic_record, read_record
from batocera_gow.host.output.retention import OutputRetention
from tests.integration.local.cleanup.manual_fixtures import tree
from tests.integration.local.output.reference_fixtures import (
    container,
)
from tests.integration.local.output.retention_fixtures import (
    payloads,
    retention,
)


def _interrupt_standalone_outcome(
    owner: OutputRetention, target: Path, patch: pytest.MonkeyPatch
) -> None:
    intent = target.parent / "payload-retirement-intent.json"
    outcome = target.parent / "payload-retirement-outcome.json"
    relative = target.relative_to(owner.output).as_posix()
    replace = Path.replace

    def refuse_outcome(path: Path, destination: Path | str) -> Path:
        if destination == outcome:
            assert not target.exists()
            assert relative in payloads(read_record(intent))
            raise OSError(errno.EIO, "fixture outcome replacement refused")
        return replace(path, destination)

    with patch.context() as local_patch:
        local_patch.setattr(Path, "replace", refuse_outcome)
        with (
            owner.locked(),
            pytest.raises(OSError, match="outcome replacement refused"),
        ):
            owner.settle()


@pytest.mark.parametrize(
    "name",
    [
        "bridge.tar",
        "windows-support-" + "1" * 32,
        "parent-support-" + "2" * 32,
    ],
)
def test_standalone_absence_requires_fresh_apply_after_failed_outcome_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """The actual payload disappears before its outcome can be published."""
    owner = retention(tmp_path)
    directory = owner.attempt()
    target = directory / name
    if name == "bridge.tar":
        target.write_bytes(b"owned archive")
    else:
        target.mkdir()
        (target / "member").write_bytes(b"owned support data")
    intent = directory / "payload-retirement-intent.json"
    outcome = directory / "payload-retirement-outcome.json"
    relative = target.relative_to(owner.output).as_posix()
    _interrupt_standalone_outcome(owner=owner, target=target, patch=monkeypatch)
    assert not outcome.exists()
    original = payloads(read_record(intent))[relative]
    reopened = OutputRetention(root=tmp_path, docker=[], environment={})
    reopened.references = owner.references
    before = tree(tmp_path)
    assert payloads(reopened.preview())[relative] == {
        "kind": "absent",
        "available": False,
        "disposition": "incomplete-retirement",
    }
    assert tree(tmp_path) == before

    with reopened.locked():
        scoped = reopened.settle(failed_attempt=reopened.attempt())
    assert payloads(scoped)[relative]["disposition"] == "not-owned-by-failed-attempt"
    assert not outcome.exists()

    transcript = tmp_path / "visibility/containers.json"
    stopped = container(mounts=[], binds=[f"{target}:/pending:ro"])
    transcript.write_text(json.dumps([stopped]), encoding="utf-8")
    with reopened.locked():
        deferred = reopened.settle()
    assert deferred["status"] == "deferred"
    assert payloads(deferred)[relative]["disposition"] == "incomplete-retirement"
    assert not outcome.exists()

    foreign = tmp_path / "outside"
    foreign.write_bytes(b"operator data")
    target.symlink_to(foreign)
    with reopened.locked():
        refused = reopened.settle()
    assert payloads(refused)[relative]["disposition"] == "symlink-preserved"
    assert target.is_symlink()
    assert foreign.read_bytes() == b"operator data"
    assert not outcome.exists()
    target.unlink()

    transcript.write_text("[]", encoding="utf-8")
    with reopened.locked():
        settled = reopened.settle()
    assert settled["status"] == "complete"
    assert payloads(settled)[relative]["disposition"] == "absent"
    assert payloads(read_record(outcome))[relative] == {
        "intent": original,
        "available": False,
        "disposition": "retired",
    }
    assert payloads(reopened.preview())[relative]["disposition"] == "absent"


@pytest.mark.parametrize("invalid", ["unknown", "escaping", "redirected", "wrong-kind"])
def test_unsafe_standalone_intent_refuses_even_without_a_payload(
    tmp_path: Path, invalid: str
) -> None:
    """Do not adopt unknown paths or unsafe original intent bindings."""
    owner = retention(tmp_path)
    directory = owner.attempt()
    target = directory / "bridge.tar"
    target.touch()
    info = target.lstat()
    target.unlink()
    relative = target.relative_to(owner.output).as_posix()
    key = {
        "unknown": f"{directory.name}/operator.tar",
        "escaping": f"{directory.name}/../bridge.tar",
    }.get(invalid, relative)
    value = {
        "schema": 1,
        "payloads": {
            key: {
                "kind": "final" if invalid == "wrong-kind" else "intermediate",
                "pin": [
                    info.st_dev,
                    info.st_ino,
                    info.st_mode,
                    info.st_uid,
                    info.st_gid,
                ],
            }
        },
    }
    intent = directory / "payload-retirement-intent.json"
    if invalid == "redirected":
        foreign = tmp_path / "operator-intent.json"
        atomic_record(foreign, value)
        intent.symlink_to(foreign)
    else:
        atomic_record(intent, value)
    with owner.locked():
        before = tree(tmp_path)
        with pytest.raises(ValueError, match="retirement"):
            owner.preview()
        with pytest.raises(ValueError, match="retirement"):
            owner.settle()
        assert tree(tmp_path) == before


def test_standalone_intent_cannot_grant_ownership_to_a_foreign_attempt(
    tmp_path: Path,
) -> None:
    """An attempt-looking path and valid-shaped intent are not build ownership."""
    owner = retention(tmp_path)
    foreign = owner.output / "attempt-foreign"
    foreign.mkdir()
    target = foreign / "bridge.tar"
    target.touch()
    info = target.lstat()
    target.unlink()
    relative = target.relative_to(owner.output).as_posix()
    atomic_record(
        foreign / "payload-retirement-intent.json",
        {
            "schema": 1,
            "payloads": {
                relative: {
                    "kind": "intermediate",
                    "pin": [
                        info.st_dev,
                        info.st_ino,
                        info.st_mode,
                        info.st_uid,
                        info.st_gid,
                    ],
                }
            },
        },
    )
    before = tree(foreign)
    assert relative not in payloads(owner.preview())
    with owner.locked():
        assert relative not in payloads(owner.settle())
    assert tree(foreign) == before
