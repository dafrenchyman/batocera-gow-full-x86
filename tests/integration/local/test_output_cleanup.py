"""Output cleanup shares real promotion, allowlist, reference and intent rules."""

import errno
import json
import shutil
from pathlib import Path

import pytest

from batocera_gow.host.output_retention import (
    OutputRetention,
    atomic_record,
    read_record,
)
from tests.integration.local.test_manual_cleanup import tree
from tests.integration.local.test_output_references import (
    container,
    scanner,
    synthetic_proc,
)


def retention(root: Path) -> OutputRetention:
    """Use real reference policy with an isolated proc/sys/container inventory."""
    visibility = root / "visibility"
    visibility.mkdir()
    proc, system = synthetic_proc(visibility)
    owner = OutputRetention(root=root, docker=[], environment={})
    owner.references = scanner(root=visibility, proc=proc, system=system, containers=[])
    owner.output.mkdir(parents=True)
    return owner


def attempt(owner: OutputRetention, *, release: str) -> tuple[Path, dict[str, object]]:
    """Produce tiny allowlisted payloads for the output-owner boundary only."""
    directory = owner.attempt()
    payload = directory / "packaging-tiny"
    payload.mkdir()
    for name in ("dependency.tar", "compiled.tar", "project.tar"):
        (payload / name).write_bytes(b"tiny owned payload")
    manifest: dict[str, object] = {
        "schema": 2,
        "status": "success",
        "image_id": "sha256:" + directory.name[-32:] * 2,
        "release": release,
        "cpu_variant": "generic" if release == "43.1" else "v3",
        "artifact": {"path": str((payload / "project.tar").relative_to(owner.root))},
        "composition": {
            "dependency_layer": str(
                (payload / "dependency.tar").relative_to(owner.root)
            ),
            "compiled_layer": str((payload / "compiled.tar").relative_to(owner.root)),
            "archives": [
                str((payload / name).relative_to(owner.root))
                for name in ("dependency.tar", "compiled.tar", "project.tar")
            ],
        },
    }
    return directory, manifest


def record(value: object) -> dict[str, object]:
    """Narrow an observed JSON object without hiding malformed fixture output."""
    assert isinstance(value, dict)
    assert all(isinstance(key, str) for key in value)
    return {str(key): item for key, item in value.items()}


def payloads(report: dict[str, object]) -> dict[str, dict[str, object]]:
    """Read observed payload decisions through their actual report schema."""
    return {name: record(value) for name, value in record(report["payloads"]).items()}


def test_both_selected_outputs_survive_canonical_rollover_and_preview_creates_nothing(
    tmp_path: Path,
) -> None:
    """Both actual working roles survive rollover without preview mutations."""
    owner = retention(tmp_path)
    first, legacy = attempt(owner, release="43.1")
    second, native = attempt(owner, release="44")
    with owner.locked():
        owner.promote(first, legacy)
        owner.promote(second, native)
    before = tree(tmp_path)
    preview = owner.preview()
    assert tree(tmp_path) == before
    assert {value["release"] for value in owner.retained_selections()} == {"43.1", "44"}
    assert all(
        value["disposition"] in ("current", "selected-dependency", "absent")
        for value in payloads(preview).values()
    )
    with owner.locked():
        assert owner.settle()["status"] == "complete"
    assert (first / "packaging-tiny/project.tar").exists()
    assert (second / "packaging-tiny/project.tar").exists()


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
        owner.promote(historical, selected)
        owner.promote(current, newer)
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


def test_interrupted_promotion_preserves_previous_and_candidate_roles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed canonical commit protects both the old and candidate archives."""
    owner = retention(tmp_path)
    first, previous = attempt(owner, release="44")
    with owner.locked():
        owner.promote(first, previous)
    second, candidate = attempt(owner, release="44")
    original = Path.replace
    canonical = owner.output / "build-manifest.json"
    failed = False

    def replace(path: Path, target: Path | str) -> Path:
        nonlocal failed
        result = original(path, target)
        if Path(target) == canonical and not failed:
            failed = True
            raise OSError(errno.EIO, "fixture post-replacement durability failure")
        return result

    monkeypatch.setattr(Path, "replace", replace)
    with owner.locked(), pytest.raises(OSError, match="durability"):
        owner.promote(second, candidate)
    selections = owner.retained_selections()
    assert {item["image_id"] for item in selections} == {
        previous["image_id"],
        candidate["image_id"],
    }
    assert json.loads(canonical.read_bytes())["image_id"] == previous["image_id"]
    with owner.locked():
        owner.settle()
    assert (first / "packaging-tiny/project.tar").exists()
    assert (second / "packaging-tiny/project.tar").exists()


def test_first_cross_profile_upgrade_preserves_previous_canonical(
    tmp_path: Path,
) -> None:
    """Bootstrap records the actual previous profile before canonical overwrite."""
    owner = retention(tmp_path)
    first, previous = attempt(owner, release="44")
    previous["evidence_root"] = str(first.relative_to(tmp_path))
    atomic_record(first / "build-manifest.json", previous)
    atomic_record(owner.output / "build-manifest.json", previous)
    second, candidate = attempt(owner, release="43.1")
    with owner.locked():
        owner.promote(second, candidate)
        assert {value["image_id"] for value in owner.retained_selections()} == {
            previous["image_id"],
            candidate["image_id"],
        }
        assert owner.settle()["status"] == "complete"
    assert (first / "packaging-tiny/project.tar").is_file()
    assert (second / "packaging-tiny/project.tar").is_file()


@pytest.mark.parametrize("failure", ["canonical", "role"])
def test_new_promotion_reconciles_only_canonically_proven_pending_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """A later promotion reconciles only an actual committed or rolled-back result."""
    owner = retention(tmp_path)
    first, previous = attempt(owner, release="44")
    with owner.locked():
        owner.promote(first, previous)
    second, candidate = attempt(owner, release="44")
    target = owner.output / (
        "build-manifest.json"
        if failure == "canonical"
        else "selections/batocera-v44-v3.json"
    )
    original = Path.replace
    failed = False

    def interrupt(path: Path, destination: Path | str) -> Path:
        nonlocal failed
        result = original(path, destination)
        if Path(destination) == target and not failed:
            failed = True
            raise OSError(errno.EIO, "fixture durable promotion interruption")
        return result

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", interrupt)
        with owner.locked(), pytest.raises(OSError, match="interruption"):
            owner.promote(second, candidate)
    if failure == "canonical":
        # The failed Build records this status after the canonical rollback.
        atomic_record(
            second / "build-manifest.json", {**candidate, "status": "not-promoted"}
        )
    assert {value["image_id"] for value in owner.retained_selections()} == {
        previous["image_id"],
        candidate["image_id"],
    }
    third, other_profile = attempt(owner, release="43.1")
    with owner.locked():
        owner.promote(third, other_profile)
        assert owner.settle()["status"] == "complete"
    required, retired = (first, second) if failure == "canonical" else (second, first)
    assert (required / "packaging-tiny/project.tar").is_file()
    assert not (retired / "packaging-tiny/project.tar").exists()
    assert (third / "packaging-tiny/project.tar").is_file()
    assert not list((owner.output / "selections").glob("*.pending.json"))


def test_staged_dependency_pointer_cannot_adopt_or_obsolete_unknown_legacy_working_role(
    tmp_path: Path,
) -> None:
    """A prepromotion runtime pointer cannot relabel unknown legacy recovery."""
    owner = retention(tmp_path)
    old, legacy = attempt(owner, release="43.1")
    staged, candidate = attempt(owner, release="43.1")
    images = owner.output / "images"
    images.mkdir()
    for directory, manifest in ((old, legacy), (staged, candidate)):
        manifest["evidence_root"] = str(directory.relative_to(tmp_path))
        atomic_record(directory / "build-manifest.json", manifest)
        atomic_record(
            images / (str(manifest["image_id"]).removeprefix("sha256:") + ".json"),
            manifest,
        )
    dependencies = owner.output / "dependencies"
    dependencies.mkdir()
    atomic_record(
        dependencies / "batocera-v43.1-generic.json",
        {
            "schema": 1,
            **record(candidate["composition"]),
            "runtime": str((staged / "runtime").relative_to(tmp_path)),
        },
    )
    current, native = attempt(owner, release="44")
    with owner.locked():
        owner.promote(current, native)
        assert {value["release"] for value in owner.retained_selections()} == {"44"}
        assert owner.settle()["status"] == "complete"
    assert (old / "packaging-tiny/project.tar").is_file()
    assert (staged / "packaging-tiny/project.tar").is_file()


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
