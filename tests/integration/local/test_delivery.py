"""Exercise immutable publication, release policy and non-atomic recovery behavior."""

import json
import os
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host import publish
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from batocera_gow.host.remote_payload.privacy import sanitize
from batocera_gow.host.remote_payload.publication import alias_plan, validate_receipt
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.publication_fixtures import publication_receipt

SHA = "a" * 40
IMAGE_ID = "sha256:" + "b" * 64
DIGEST = "sha256:" + "c" * 64
BUILD_ID = "6" * 32
IMMUTABLE_REF = REPOSITORY + ":batocera-v43.1-generic-build-" + BUILD_ID
LATEST = REPOSITORY + ":latest"
RELEASE43 = REPOSITORY + ":batocera-v43.1"
POLICY: dict[str, Json] = {
    "releases": [
        {"release": "43.1", "default_variant": "generic"},
        {"release": "44", "default_variant": "v3"},
    ]
}


class RegistryFixture:
    """Stateful registry/config observations, with failure at each process stage."""

    def __init__(self) -> None:
        """Keep an independently published default and an unpushed local candidate."""
        self.calls: list[tuple[str, ...]] = []
        self.tags: dict[str, str] = {}
        self.registry: dict[str, str] = {LATEST: "sha256:" + "0" * 64}
        self.configs: dict[str, str] = {"sha256:" + "0" * 64: "sha256:" + "9" * 64}
        self.labels: dict[str, dict[str, Json]] = {
            "sha256:" + "9" * 64: {
                "org.opencontainers.image.version": "43.1",
                "io.gow.full-x86.cpu-variant": "generic",
                "io.gow.full-x86.display-backend": "xwayland-openbox",
                "org.opencontainers.image.revision": "d" * 40,
                "io.gow.full-x86.input.sha256": "4" * 64,
                "io.gow.full-x86.source.kind": "git",
                "io.gow.full-x86.build-id": BUILD_ID,
            }
        }
        self.image_labels: dict[str, Json] = {}
        self.null_labels: set[str] = set()
        self.dirty: bool = False
        self.fail_push: str | None = None
        self.fail_tag: str | None = None
        self.fail_verify: str | None = None
        self.wrong_digest: str | None = None
        self.mutate_failed_push: bool = False
        self.inspect_errors: dict[str, str] = {}
        self.push_digest: str = DIGEST

    def _image(self, command: list[str]) -> str:
        reference = command[-1]
        image = self.configs.get(
            reference.split("@")[-1], self.tags.get(reference, IMAGE_ID)
        )
        if command[4] == "{{json .Config.Labels}}":
            return (
                "null"
                if image in self.null_labels
                else json.dumps(self.labels.get(image, self.image_labels))
            )
        return image

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Model only external process data; all publisher decisions run unchanged."""
        assert stdin is None
        del check
        self.calls.append(tuple(args))
        command = list(args)
        value = ""
        if command[:2] == ["git", "rev-parse"]:
            value = SHA
        elif command[:2] == ["git", "status"]:
            value = " M source.py" if self.dirty else ""
        elif command[:3] == ["docker", "image", "inspect"]:
            value = self._image(command)
        elif command[:3] == ["docker", "manifest", "inspect"]:
            return self._manifest(command)
        elif command[:2] == ["docker", "tag"]:
            if command[-1] == self.fail_tag:
                message = "tag failed"
                raise publish.DeliveryError(message)
            self.tags[command[-1]] = command[-2]
        elif command[:2] == ["docker", "push"]:
            self._push(command[-1])
        elif command[:2] == ["docker", "pull"]:
            reference = command[-1]
            if reference in self.registry:
                self.tags.setdefault(reference, self.configs[self.registry[reference]])
        else:
            raise AssertionError(command)
        return subprocess.CompletedProcess(command, 0, value, "")

    def _manifest(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        reference = command[-1]
        if reference in self.inspect_errors:
            return subprocess.CompletedProcess(
                command, 1, "", self.inspect_errors[reference]
            )
        if reference == self.fail_verify and reference in self.pushed():
            return subprocess.CompletedProcess(command, 1, "", "unauthorized")
        if reference not in self.registry:
            return subprocess.CompletedProcess(command, 1, "", "manifest unknown")
        value = json.dumps({"Descriptor": {"digest": self.registry[reference]}})
        return subprocess.CompletedProcess(command, 0, value, "")

    def _push(self, reference: str) -> None:
        if reference == self.fail_push and not self.mutate_failed_push:
            message = "push failed"
            raise publish.DeliveryError(message)
        digest = (
            "sha256:" + "d" * 64 if reference == self.wrong_digest else self.push_digest
        )
        self.registry[reference] = digest
        self.configs[digest] = self.tags[reference]
        if reference == self.fail_push:
            message = "reply lost after mutation"
            raise publish.DeliveryError(message)

    def pushed(self) -> list[str]:
        """Return actual attempted registry writes, in process order."""
        return [call[-1] for call in self.calls if call[:2] == ("docker", "push")]


def write_build(
    *,
    root: Path,
    output: Path,
    registry: RegistryFixture,
    profile: str = "batocera-v43.1-generic",
    worktree: bool = False,
) -> dict[str, Json]:
    """Supply real source/staged trees and independently labelled candidate metadata."""
    selection = profile_selection(profile)
    runtime = output / "runtime"
    (runtime / "batocera_gow/runtime").mkdir(parents=True, exist_ok=True)
    (runtime / "batocera_gow/runtime/app.py").write_text(
        '"""Staged application."""\n', encoding="utf-8"
    )
    (runtime / "image-selection.json").write_text(
        json.dumps(selection.record()), encoding="utf-8"
    )
    source_runtime = root / "src/batocera_gow/runtime"
    source_runtime.mkdir(parents=True, exist_ok=True)
    (source_runtime / "app.py").write_text(
        '"""Staged application."""\n', encoding="utf-8"
    )
    kind = "worktree" if worktree else "git"
    revision = "worktree" if worktree else SHA
    manifest: dict[str, Json] = {
        "schema": 2,
        "status": "success",
        "inventory_verified": True,
        **selection.record(),
        "source_kind": kind,
        "build_id": BUILD_ID,
        "adapter_revision": revision,
        "local_image": "batocera-gow-full-experiment:"
        + selection.immutable_tag(BUILD_ID),
        "image_id": IMAGE_ID,
        "input_sha256": "4" * 64,
        "input_md5": "5" * 32,
    }
    registry.image_labels = {
        "org.opencontainers.image.version": selection.release,
        "io.gow.full-x86.cpu-variant": selection.cpu_variant,
        "io.gow.full-x86.display-backend": selection.display_backend,
        "org.opencontainers.image.revision": revision,
        "io.gow.full-x86.source.kind": kind,
        "io.gow.full-x86.input.sha256": "4" * 64,
        "io.gow.full-x86.input.md5": "5" * 32,
        "io.gow.full-x86.build-id": BUILD_ID,
        "io.gow.full-x86.experimental": "true",
    }
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (root / "SOURCE.md").write_text(
        "Recipient source and build directions.\n", encoding="utf-8"
    )
    sources: dict[str, Json] = {
        "schema": 1,
        "selections": {
            profile: {
                "input_sha256": "4" * 64,
                "recipient_directions": "SOURCE.md",
                "source_tree": "https://example.invalid/source",
                "build_directions": "https://example.invalid/build",
                "exact_binary_revision_known": False,
                "preserved_notices": ["/NOTICE"],
                "dependency_directions": "SOURCE.md",
            }
        },
    }
    (root / "build-assets/publication-sources.json").write_text(
        json.dumps(sources), encoding="utf-8"
    )
    (output / "stock-manifest.json").write_text(
        json.dumps(
            {
                "schema": 2,
                "entries": {"/NOTICE": {"type": 32768, "size": 12}},
            }
        ),
        encoding="utf-8",
    )
    return manifest


@pytest.fixture
def publication(tmp_path: Path) -> tuple[publish.Publisher, RegistryFixture, Path]:
    """Supply actual owned evidence and only replace Git/Docker process effects."""
    (tmp_path / ".git").mkdir()
    for name in ("src", "build-assets", "nix"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (tmp_path / "src/adapter.py").write_text('"""Adapter input."""\n', encoding="utf-8")
    (tmp_path / "build-assets/publication-policy.json").write_text(
        json.dumps(POLICY), encoding="utf-8"
    )
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    registry = RegistryFixture()
    write_build(root=tmp_path, output=output, registry=registry)
    return (
        publish.Publisher(paths=ProjectPaths(tmp_path), output=output, runner=registry),
        registry,
        output,
    )


@pytest.fixture
def worktree_publication(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> tuple[publish.Publisher, RegistryFixture, Path]:
    """Record the real current worktree and staged runtime without Git authorization."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root, output=output, registry=registry, worktree=True
    )
    registry.dirty = True
    return publication


def test_maintenance_is_immutable_then_release_only(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """Older maintenance never moves latest, even when it was published last."""
    publisher, registry, output = publication
    latest = registry.registry[LATEST]
    result = publisher.publish()
    assert registry.pushed() == [IMMUTABLE_REF, RELEASE43]
    assert registry.registry[RELEASE43] == DIGEST
    assert registry.registry[LATEST] == latest
    assert result is not None
    assert validate_receipt(result) == result
    assert result["latest_disposition"] == "untouched"
    assert publish.read_json(output / "publication-manifest.json") == result


def test_current_default_is_variant_release_then_latest(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """All current44 aliases follow immutable publication and verify its digest."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    historical = registry.registry.copy()
    result = publisher.publish()
    assert registry.pushed() == [
        REPOSITORY + ":batocera-v44-v3-build-" + BUILD_ID,
        REPOSITORY + ":batocera-v44-v3",
        REPOSITORY + ":batocera-v44",
        LATEST,
    ]
    assert result is not None
    assert result["latest_disposition"] == "updated"
    assert validate_receipt(result) == result
    assert registry.registry[LATEST] != historical[LATEST]
    assert all(
        registry.registry[reference] == DIGEST for reference in registry.pushed()
    )


@pytest.mark.parametrize("worktree", [False, True])
@pytest.mark.parametrize("existing", ["same-image", "different-image"])
def test_immutable_reuse_and_collision(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    *,
    worktree: bool,
    existing: str,
) -> None:
    """Config collisions refuse all writes; matching immutable tags are not pushed."""
    publisher, registry, output = publication
    manifest = write_build(
        root=publisher.paths.root, output=output, registry=registry, worktree=worktree
    )
    immutable = REPOSITORY + ":" + str(manifest["local_image"]).split(":", 1)[1]
    registry.registry[immutable] = DIGEST
    registry.configs[DIGEST] = IMAGE_ID
    registry.tags[immutable] = (
        IMAGE_ID if existing == "same-image" else "sha256:" + "e" * 64
    )
    if existing == "same-image":
        result = publisher.publish(working_tree=worktree)
        assert registry.pushed() == [RELEASE43]
        assert result is not None
        assert result["immutable_status"] == "reused"
    else:
        with pytest.raises(publish.DeliveryError):
            publisher.publish(working_tree=worktree)
        assert registry.pushed() == []
        assert (
            publish.read_json(output / "publication-manifest.json")["status"]
            == "failed"
        )
    assert registry.registry[immutable] == DIGEST


@pytest.mark.parametrize(
    ("stage", "failure"),
    [
        (stage, failure)
        for stage in range(4)
        for failure in ("tag", "push", "verification", "lost-reply")
    ]
    + [(stage, "wrong-digest") for stage in (1, 2, 3)],
)
def test_each_stage_stops_later_aliases_and_retains_partial_recovery(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    stage: int,
    failure: str,
) -> None:
    """No failed tag/push/verification implies rollback or leaves stale success."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    references = [
        REPOSITORY + ":batocera-v44-v3-build-" + BUILD_ID,
        REPOSITORY + ":batocera-v44-v3",
        REPOSITORY + ":batocera-v44",
        LATEST,
    ]
    reference = references[stage]
    (output / "publication-manifest.json").write_text(
        '{"status":"success"}', encoding="utf-8"
    )
    if failure == "tag":
        registry.fail_tag = reference
    elif failure in {"push", "lost-reply"}:
        registry.fail_push = reference
        registry.mutate_failed_push = failure == "lost-reply"
    elif failure == "verification":
        registry.fail_verify = reference
    else:
        registry.wrong_digest = reference
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    receipt = publish.read_json(output / "publication-manifest.json")
    assert receipt["status"] == "failed"
    assert receipt["failed_stage"] == reference
    latest = "unknown" if stage == 3 and failure != "tag" else "untouched"
    assert receipt["latest_disposition"] == latest
    assert not any(later in registry.pushed() for later in references[stage + 1 :])
    if stage:
        assert receipt["digest"] == DIGEST
    stages = [record(item) for item in sequence(receipt["aliases"])]
    assert all(item["status"] == "verified" for item in stages[: max(stage - 1, 0)])
    with pytest.raises((TypeError, ValueError)):
        validate_receipt(receipt)
    if failure == "lost-reply":
        assert registry.registry[reference] == DIGEST
        assert (
            receipt["immutable_status"] == "push-unknown"
            if stage == 0
            else stages[stage - 1]["status"] == "push-unknown"
        )


@pytest.mark.parametrize("stage", ["immutable", "release"])
def test_retry_recovers_partial_aliases_without_republishing_immutable(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    stage: str,
) -> None:
    """Lost upload replies and stopped aliases recover by verified immutable reuse."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    registry.fail_push = (
        REPOSITORY + ":batocera-v44-v3-build-" + BUILD_ID
        if stage == "immutable"
        else REPOSITORY + ":batocera-v44"
    )
    registry.mutate_failed_push = stage == "immutable"
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    failed = publish.read_json(output / "publication-manifest.json")
    assert failed["digest"] == (None if stage == "immutable" else DIGEST)
    if stage == "release":
        assert record(sequence(failed["aliases"])[0])["status"] == "verified"
    else:
        assert failed["immutable_status"] == "push-unknown"
    assert failed["latest_disposition"] == "untouched"
    registry.fail_push = None
    registry.mutate_failed_push = False
    registry.calls.clear()
    recovered = publisher.publish()
    assert recovered is not None
    assert recovered["immutable_status"] == "reused"
    assert registry.pushed() == [
        REPOSITORY + ":batocera-v44-v3",
        REPOSITORY + ":batocera-v44",
        LATEST,
    ]
    assert validate_receipt(recovered)["latest_disposition"] == "updated"


@pytest.mark.parametrize("persistent", [False, True])
def test_receipt_write_failure_clears_both_selected_success_destinations(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    monkeypatch: pytest.MonkeyPatch,
    *,
    persistent: bool,
) -> None:
    """A late write error cannot leave a success receipt authorizing delivery."""
    publisher, registry, output = publication
    retained = output / "attempt-selected44"
    retained.mkdir()
    manifest = write_build(
        root=publisher.paths.root,
        output=retained,
        registry=registry,
        profile="batocera-v44-v3",
    )
    manifest["evidence_root"] = str(retained.relative_to(publisher.paths.root))
    for directory in (output, retained):
        (directory / "build-manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
    selected = publish.Publisher(
        paths=publisher.paths, output=retained, runner=registry
    )
    assert selected.publish() is not None
    canonical_receipt = output / "publication-manifest.json"
    retained_receipt = retained / "publication-manifest.json"
    original = publish.atomic_json
    failure_seen = False

    def failed_write(paths: ProjectPaths, path: Path, value: Json) -> None:
        nonlocal failure_seen
        if path == canonical_receipt and (
            record(value)["status"] == "success" or (persistent and failure_seen)
        ):
            failure_seen = True
            message = "owned receipt storage unavailable"
            raise OSError(message)
        original(paths, path, value)

    monkeypatch.setattr(publish, "atomic_json", failed_write)
    with pytest.raises(publish.DeliveryError):
        selected.publish()
    assert failure_seen
    assert registry.registry[LATEST] == DIGEST
    for path in (canonical_receipt, retained_receipt):
        if persistent:
            assert not path.exists()
        else:
            receipt = publish.read_json(path)
            assert receipt["status"] == "failed"
            assert receipt["failed_stage"] == "receipt"
            assert receipt["latest_disposition"] == "updated"


@pytest.mark.parametrize(
    "damage",
    [
        "unknown-release",
        "wrong-default",
        "missing-release",
        "missing-variant",
        "missing-backend",
        "missing-input",
        "missing-revision",
        "missing-source-kind",
        "missing-build",
        "wrong-source-kind",
        "wrong-build",
        "null-label-object",
        "missing-latest",
        "auth",
    ],
)
def test_stale_or_ambiguous_published_default_refuses_before_writes(
    publication: tuple[publish.Publisher, RegistryFixture, Path], damage: str
) -> None:
    """Local policy cannot promote44 over a verified newer/unknown latest release."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    baseline = registry.labels["sha256:" + "9" * 64]
    if damage == "unknown-release":
        baseline["org.opencontainers.image.version"] = "45"
    elif damage == "wrong-default":
        baseline.update(
            {
                "org.opencontainers.image.version": "44",
                "io.gow.full-x86.cpu-variant": "generic",
            }
        )
    elif damage == "wrong-source-kind":
        baseline["io.gow.full-x86.source.kind"] = "worktree"
    elif damage == "wrong-build":
        baseline["io.gow.full-x86.build-id"] = "invalid"
    elif damage == "null-label-object":
        registry.null_labels.add("sha256:" + "9" * 64)
    elif damage.startswith("missing-") and damage != "missing-latest":
        key = {
            "missing-release": "org.opencontainers.image.version",
            "missing-variant": "io.gow.full-x86.cpu-variant",
            "missing-backend": "io.gow.full-x86.display-backend",
            "missing-input": "io.gow.full-x86.input.sha256",
            "missing-revision": "org.opencontainers.image.revision",
            "missing-source-kind": "io.gow.full-x86.source.kind",
            "missing-build": "io.gow.full-x86.build-id",
        }[damage]
        del baseline[key]
    elif damage == "missing-latest":
        del registry.registry[LATEST]
    else:
        registry.inspect_errors[LATEST] = "unauthorized"
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert registry.pushed() == []
    assert not any(call[:2] == ("docker", "tag") for call in registry.calls)
    assert publish.read_json(output / "publication-manifest.json")["status"] == "failed"


@pytest.mark.parametrize(
    "damage", ["none", "missing-build", "wrong-build", "wrong-revision"]
)
def test_modern_worktree_default_requires_complete_matching_source_provenance(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    damage: str,
) -> None:
    """Only agreeing modern worktree labels establish existing latest identity."""
    publisher, registry, _output = publication
    baseline = registry.labels["sha256:" + "9" * 64]
    baseline.update(
        {
            "io.gow.full-x86.source.kind": "worktree",
            "org.opencontainers.image.revision": "worktree",
            "io.gow.full-x86.build-id": BUILD_ID,
        }
    )
    if damage == "missing-build":
        del baseline["io.gow.full-x86.build-id"]
    elif damage == "wrong-build":
        baseline["io.gow.full-x86.build-id"] = "invalid"
    elif damage == "wrong-revision":
        baseline["org.opencontainers.image.revision"] = "invalid"
    if damage == "none":
        receipt = publisher.publish()
        assert receipt is not None
        assert receipt["latest_disposition"] == "untouched"
        assert record(receipt["published_default"])["adapter_revision"] == "worktree"
    else:
        with pytest.raises(publish.DeliveryError):
            publisher.publish()
        assert registry.pushed() == []


@pytest.mark.parametrize("phase", ["eligibility", "immutable"])
def test_advancing_latest_stops_stale_publication_without_mutating_aliases(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    phase: str,
) -> None:
    """A concurrently advanced default cannot be silently replaced by stale policy."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    immutable = REPOSITORY + ":batocera-v44-v3-build-" + BUILD_ID
    future_digest, future_image = "sha256:" + "e" * 64, "sha256:" + "f" * 64
    registry.configs[future_digest] = future_image
    registry.labels[future_image] = {
        **registry.labels["sha256:" + "9" * 64],
        "org.opencontainers.image.version": "45",
        "io.gow.full-x86.display-backend": "simulated-future",
    }
    advanced = False

    def advancing_registry(
        args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        nonlocal advanced
        result = registry(args, stdin=stdin, check=check)
        observation = (
            list(args[:3]) == ["docker", "manifest", "inspect"] and args[-1] == LATEST
        )
        upload = list(args[:2]) == ["docker", "push"] and args[-1] == immutable
        if not advanced and (
            (phase == "eligibility" and observation)
            or (phase == "immutable" and upload)
        ):
            registry.registry[LATEST] = future_digest
            advanced = True
        return result

    publisher.run = advancing_registry
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    receipt = publish.read_json(output / "publication-manifest.json")
    assert advanced
    assert registry.registry[LATEST] == future_digest
    assert receipt["failed_stage"] == "eligibility"
    assert receipt["latest_disposition"] == "untouched"
    assert receipt["digest"] == (DIGEST if phase == "immutable" else None)
    assert registry.pushed() == ([immutable] if phase == "immutable" else [])


@pytest.mark.parametrize(
    "policy",
    [
        {
            "releases": [
                {"release": "44", "default_variant": "v3"},
                {"release": "44", "default_variant": "generic"},
            ]
        },
        {"releases": [{"release": "44", "default_variant": "unspecified"}]},
        {"releases": [{"release": "43.1", "default_variant": "generic"}]},
    ],
)
def test_ambiguous_or_uncovered_local_policy_refuses_before_registry(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    policy: dict[str, Json],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid policy cannot authorize registry writes, even with fresh source."""
    publisher, registry, output = publication
    (publisher.paths.root / "build-assets/publication-policy.json").write_text(
        json.dumps(policy), encoding="utf-8"
    )
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    publish.validate_build(paths=publisher.paths, output=output, runner=registry)
    monkeypatch.setattr(
        sys,
        "argv",
        ["batocera-gow-publish", "--project-root", str(publisher.paths.root)],
    )
    monkeypatch.setattr(publish, "SystemRunner", lambda _paths, _environment: registry)
    assert publish.main() == 1
    assert not any(
        call[:2]
        in {
            ("docker", "manifest"),
            ("docker", "pull"),
            ("docker", "tag"),
            ("docker", "push"),
        }
        for call in registry.calls
    )


@pytest.mark.parametrize(
    "field",
    [
        "source_kind",
        "adapter_revision",
        "local_image",
        "image_id",
        "inventory_verified",
        "release",
        "build_id",
        "input_sha256",
        "input_md5",
    ],
)
def test_missing_or_disagreeing_provenance_never_reaches_registry(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path], field: str
) -> None:
    """A source/image identity string alone does not authorize publication."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    manifest[field] = None
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises((publish.DeliveryError, TypeError, ValueError)):
        publisher.publish(working_tree=True)
    assert not any(
        call[:2]
        in {
            ("docker", "manifest"),
            ("docker", "pull"),
            ("docker", "push"),
            ("docker", "tag"),
        }
        for call in registry.calls
    )


@pytest.mark.parametrize(
    "field",
    [
        "org.opencontainers.image.version",
        "io.gow.full-x86.cpu-variant",
        "io.gow.full-x86.display-backend",
        "org.opencontainers.image.revision",
        "io.gow.full-x86.input.sha256",
        "io.gow.full-x86.input.md5",
        "io.gow.full-x86.source.kind",
        "io.gow.full-x86.build-id",
    ],
)
def test_image_metadata_disagreement_refuses_before_registry(
    publication: tuple[publish.Publisher, RegistryFixture, Path], field: str
) -> None:
    """The loaded candidate must agree with build provenance, not just image name."""
    publisher, registry, _output = publication
    registry.image_labels[field] = "disagrees"
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert registry.pushed() == []
    assert not any(call[:2] == ("docker", "manifest") for call in registry.calls)


@pytest.mark.parametrize("damage", ["wrong-selection", "missing-selection"])
def test_staged_config_changes_do_not_retarget_selected_image(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    damage: str,
) -> None:
    """Publication validates embedded image labels, not later staging edits."""
    publisher, registry, output = publication
    path = output / "runtime/image-selection.json"
    if damage == "missing-selection":
        path.unlink()
    else:
        path.write_text(
            json.dumps(profile_selection("batocera-v44-v3").record()), encoding="utf-8"
        )
    receipt = publisher.publish(dry_run=True)
    assert receipt is None
    assert registry.pushed() == []


@pytest.mark.parametrize("area", ["declared", "staged"])
@pytest.mark.parametrize(
    "damage", ["content", "mode", "addition", "removal", "symlink"]
)
def test_source_or_staged_runtime_drift_keeps_selected_image(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    area: str,
    damage: str,
) -> None:
    """Later local edits do not change the selected immutable built image."""
    publisher, registry, output = worktree_publication
    target = (
        publisher.paths.root / "src/adapter.py"
        if area == "declared"
        else output / "runtime/batocera_gow/runtime/app.py"
    )
    if damage == "content":
        target.write_text("changed\n", encoding="utf-8")
    elif damage == "mode":
        target.chmod(target.stat().st_mode ^ 0o100)
    elif damage == "addition":
        target.with_name("new.py").write_text("new\n", encoding="utf-8")
    else:
        target.unlink()
        if damage == "symlink":
            target.symlink_to(publisher.paths.root / "pyproject.toml")
    publisher.publish(working_tree=True, dry_run=True)
    assert registry.pushed() == []


@pytest.mark.parametrize("worktree", [False, True])
@pytest.mark.parametrize("area", ["declared", "staged"])
def test_source_drift_after_immutable_preserves_alias_publication(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    area: str,
    *,
    worktree: bool,
) -> None:
    """Later source edits do not retarget the immutable built image."""
    publisher, registry, output = publication
    write_build(
        root=publisher.paths.root, output=output, registry=registry, worktree=worktree
    )
    target = (
        publisher.paths.root / "src/adapter.py"
        if area == "declared"
        else output / "runtime/batocera_gow/runtime/app.py"
    )

    def changing_upload(
        args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        result = registry(args, stdin=stdin, check=check)
        if list(args[:2]) == ["docker", "push"]:
            target.write_text("changed\n", encoding="utf-8")
        return result

    publisher.run = changing_upload
    receipt = publisher.publish(working_tree=worktree)
    assert receipt is not None
    assert receipt["status"] == "success"
    assert receipt["digest"] == DIGEST
    assert len(registry.pushed()) == 2


@pytest.mark.parametrize("worktree", [False, True])
def test_dry_run_preserves_receipts_and_has_no_registry_or_auth_effects(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    capsys: pytest.CaptureFixture[str],
    *,
    worktree: bool,
) -> None:
    """A local alias plan does not claim observed registry eligibility."""
    publisher, registry, output = publication
    manifest = write_build(
        root=publisher.paths.root, output=output, registry=registry, worktree=worktree
    )
    previous = '{"status":"success"}\n'
    destination = output / "publication-manifest.json"
    destination.write_text(previous, encoding="utf-8")
    assert publisher.publish(working_tree=worktree, dry_run=True) is None
    immutable = REPOSITORY + ":" + str(manifest["local_image"]).split(":", 1)[1]
    assert capsys.readouterr().out.splitlines() == [immutable, RELEASE43]
    assert destination.read_text(encoding="utf-8") == previous
    assert not any(
        call[:2]
        in {
            ("docker", "manifest"),
            ("docker", "pull"),
            ("docker", "tag"),
            ("docker", "push"),
            ("docker", "login"),
        }
        for call in registry.calls
    )


@pytest.mark.parametrize("failure", ["missing-stock", "worktree-without-opt-in"])
def test_stock_and_committed_authorization_remain_required(
    publication: tuple[publish.Publisher, RegistryFixture, Path], failure: str
) -> None:
    """A publication never guesses a different source kind or rebuilds missing input."""
    publisher, registry, output = publication
    if failure == "missing-stock":
        (output / "stock-manifest.json").unlink()
    else:
        write_build(
            root=publisher.paths.root, output=output, registry=registry, worktree=True
        )
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert registry.pushed() == []


@pytest.mark.parametrize(
    "diagnostic",
    [
        "unauthorized TOKEN=secret",
        "denied: manifest unknown TOKEN=secret",
        "forbidden: no such manifest",
        "authentication required: manifest unknown",
        "connection refused",
    ],
)
def test_registry_authentication_is_not_absence(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    diagnostic: str,
) -> None:
    """Unknown/auth failures never authorize immutable replacement."""
    publisher, registry, output = publication
    registry.inspect_errors[IMMUTABLE_REF] = diagnostic
    with pytest.raises(publish.DeliveryError) as caught:
        publisher.publish()
    assert "secret" not in str(caught.value)
    assert registry.pushed() == []
    assert publish.read_json(output / "publication-manifest.json")["status"] == "failed"


def test_alias_policy_sequence_preserves_variant_and_newer_defaults() -> None:
    """Simulated generic44/45 alias outcomes do not enable unsupported runtimes."""
    policy45: dict[str, Json] = {
        "releases": [
            *sequence(POLICY["releases"]),
            {"release": "45", "default_variant": "generic"},
        ]
    }
    aliases = [
        alias_plan({"release": "43.1", "cpu_variant": "generic"}, POLICY),
        alias_plan({"release": "44", "cpu_variant": "v3"}, POLICY),
        alias_plan({"release": "44", "cpu_variant": "generic"}, POLICY),
        alias_plan({"release": "44", "cpu_variant": "v3"}, POLICY),
        alias_plan({"release": "45", "cpu_variant": "generic"}, policy45),
        alias_plan({"release": "44", "cpu_variant": "v3"}, policy45),
    ]
    assert [
        [reference.removeprefix(REPOSITORY + ":") for reference in plan]
        for plan in aliases
    ] == [
        ["batocera-v43.1"],
        ["batocera-v44-v3", "batocera-v44", "latest"],
        ["batocera-v44-generic"],
        ["batocera-v44-v3", "batocera-v44", "latest"],
        ["batocera-v45-generic", "batocera-v45", "latest"],
        ["batocera-v44-v3", "batocera-v44"],
    ]


@pytest.mark.parametrize("release", ["44", "45"])
def test_unsupported_generic_build_refuses_before_publication(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    release: str,
) -> None:
    """Simulated alias policy does not admit unimplemented runtime selections."""
    publisher, registry, output = publication
    path = output / "build-manifest.json"
    manifest = publish.read_json(path)
    manifest.update(
        release=release, cpu_variant="generic", display_backend="stock-labwc"
    )
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert registry.calls == []


def test_retained_publication_survives_canonical_other_release_and_failure(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """An exact44 selection cannot mutate another release's canonical evidence."""
    publisher, registry, output = publication
    canonical_build = publish.read_json(output / "build-manifest.json")
    canonical_build["image_id"] = "sha256:" + "7" * 64
    (output / "build-manifest.json").write_text(
        json.dumps(canonical_build), encoding="utf-8"
    )
    retained = output / "attempt-selected44"
    retained.mkdir()
    manifest = write_build(
        root=publisher.paths.root,
        output=retained,
        registry=registry,
        profile="batocera-v44-v3",
    )
    manifest["evidence_root"] = str(retained.relative_to(publisher.paths.root))
    (retained / "build-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    canonical = output / "publication-manifest.json"
    canonical.write_text(
        '{"status":"success","image_id":"other-image"}', encoding="utf-8"
    )
    previous = canonical.read_bytes()
    publisher.output = retained
    first = publisher.publish()
    assert first is not None
    assert first["release"] == "44"
    assert canonical.read_bytes() == previous
    registry.fail_push = REPOSITORY + ":batocera-v44"
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert (
        publish.read_json(retained / "publication-manifest.json")["status"] == "failed"
    )
    assert canonical.read_bytes() == previous


def test_diagnostics_redact_secrets_but_retain_safe_lines() -> None:
    """Private credential lines and nested fields never become diagnostic evidence."""
    value = record(
        sanitize(
            {
                "logs": (
                    "frontend started\nAuthorization: Bearer private\ncontroller ready"
                ),
                "access_token": "private",
            }
        )
    )
    assert "private" not in json.dumps(value)
    assert "frontend started" in str(value["logs"])
    assert "controller ready" in str(value["logs"])


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "unknown-digest",
        "wrong-config",
        "conflicting-label",
        "null-label",
        "conflicting-source",
        "missing-input-label",
        "absent-historical-labels",
        "null-historical-label-object",
        "missing-attested-input",
    ],
)
def test_real_historical_seed_uses_exact_policy_attestation_not_invented_labels(
    publication: tuple[publish.Publisher, RegistryFixture, Path], damage: str
) -> None:
    """The accepted seed can precede44 despite lacking modern selection labels."""
    publisher, registry, output = publication
    policy = publish.read_json(
        Path(__file__).resolve().parents[3] / "build-assets/publication-policy.json"
    )
    (publisher.paths.root / "build-assets/publication-policy.json").write_text(
        json.dumps(policy), encoding="utf-8"
    )
    baseline = record(sequence(policy["published_defaults"])[0])
    if damage == "missing-attested-input":
        del baseline["input_sha256"]
        policy["published_defaults"] = [baseline]
        (publisher.paths.root / "build-assets/publication-policy.json").write_text(
            json.dumps(policy), encoding="utf-8"
        )
    digest, config = str(baseline["digest"]), str(baseline["image_id"])
    registry.registry[LATEST] = (
        digest if damage != "unknown-digest" else "sha256:" + "6" * 64
    )
    registry.configs[registry.registry[LATEST]] = (
        config if damage != "wrong-config" else "sha256:" + "7" * 64
    )
    labels: dict[str, Json] = {
        "org.opencontainers.image.version": "43.1",
        "io.gow.full-x86.input.sha256": (
            # pragma: allowlist nextline secret -- public Batocera 43.1 input SHA-256.
            "7ac08d5fcf6f9c00e85e71b6d0c68ddffe710f1e0667aab2931c5bf1509018b8"
        ),
    }
    if damage == "conflicting-label":
        labels["io.gow.full-x86.cpu-variant"] = "v3"
    elif damage == "null-label":
        labels["io.gow.full-x86.input.sha256"] = None
    elif damage == "conflicting-source":
        labels["io.gow.full-x86.display-backend"] = "foreign"
    elif damage == "missing-input-label":
        del labels["io.gow.full-x86.input.sha256"]
    elif damage == "absent-historical-labels":
        labels.clear()
    elif damage == "null-historical-label-object":
        registry.null_labels.add(config)
    registry.labels[registry.configs[registry.registry[LATEST]]] = labels
    write_build(
        root=publisher.paths.root,
        output=output,
        registry=registry,
        profile="batocera-v44-v3",
    )
    if damage in {
        "none",
        "missing-input-label",
        "absent-historical-labels",
        "null-historical-label-object",
    }:
        result = publisher.publish()
        assert result is not None
        observed = record(result["published_default"])
        assert observed["image_id"] == config
        assert observed["digest"] == digest
        assert observed["cpu_variant"] == "generic"
        assert observed["display_backend"] == "xwayland-openbox"
        assert registry.pushed()[-1] == LATEST
    else:
        with pytest.raises((publish.DeliveryError, ValueError, TypeError)):
            publisher.publish()
        assert registry.pushed() == []


def test_registry_sequence_maintenance_variants_and_default_advance(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """Exercise the full alias sequence at the real registry lifecycle boundary."""
    publisher, registry, output = publication
    policy45: dict[str, Json] = {
        "releases": [
            *sequence(POLICY["releases"]),
            {"release": "45", "default_variant": "generic"},
        ]
    }
    cases = [
        ("43.1", "generic", "xwayland-openbox", ["batocera-v43.1"]),
        ("44", "v3", "stock-labwc", ["batocera-v44-v3", "batocera-v44", "latest"]),
        ("44", "generic", "simulated-generic", ["batocera-v44-generic"]),
        ("44", "v3", "stock-labwc", ["batocera-v44-v3", "batocera-v44", "latest"]),
        (
            "45",
            "generic",
            "simulated-future",
            ["batocera-v45-generic", "batocera-v45", "latest"],
        ),
        ("44", "v3", "stock-labwc", ["batocera-v44-v3", "batocera-v44"]),
    ]
    for index, (release, variant, backend, aliases) in enumerate(cases):
        policy = POLICY if index < 4 else policy45
        (publisher.paths.root / "build-assets/publication-policy.json").write_text(
            json.dumps(policy), encoding="utf-8"
        )
        attempt = output / f"attempt-policy-{index}"
        attempt.mkdir()
        manifest = write_build(
            root=publisher.paths.root,
            output=attempt,
            registry=registry,
            profile="batocera-v44-v3",
        )
        manifest["evidence_root"] = str(attempt.relative_to(publisher.paths.root))
        image, digest = f"sha256:{index + 11:064x}", f"sha256:{index + 1:064x}"
        revision = f"{index + 1:040x}"
        build_id = f"{index + 1:032x}"
        immutable = f"{REPOSITORY}:batocera-v{release}-{variant}-build-{build_id}"
        manifest.update(
            release=release,
            cpu_variant=variant,
            display_backend=backend,
            image_id=image,
            adapter_revision=revision,
            build_id=build_id,
            local_image="batocera-gow-full-experiment:" + immutable.split(":", 1)[1],
        )
        (attempt / "build-manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        (output / "build-manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
        registry.labels[image] = {
            **registry.image_labels,
            "org.opencontainers.image.version": release,
            "io.gow.full-x86.cpu-variant": variant,
            "io.gow.full-x86.display-backend": backend,
            "org.opencontainers.image.revision": revision,
            "io.gow.full-x86.build-id": build_id,
        }
        registry.push_digest = digest
        from_build: dict[str, Json] = {
            "release": release,
            "cpu_variant": variant,
            "display_backend": backend,
            "source_kind": "git",
            "build_id": build_id,
            "adapter_revision": revision,
            "image_id": image,
            "input_sha256": manifest["input_sha256"],
            "input_md5": manifest["input_md5"],
            "immutable_reference": immutable,
            "policy": policy,
        }
        policy_path = publisher.paths.root / "build-assets/publication-policy.json"
        expected_config = policy_path.read_text(encoding="utf-8")

        def verify_build(
            expected_config: str = expected_config, policy_path: Path = policy_path
        ) -> None:
            if policy_path.read_text(encoding="utf-8") != expected_config:
                message = "publication policy changed during registry publication"
                raise publish.DeliveryError(message)

        before = registry.registry.copy()
        offset = len(registry.pushed())
        selected = publish.Publisher(
            paths=publisher.paths, output=attempt, runner=registry
        )
        result = selected.publish_registry(
            receipt=from_build, verify_build=verify_build
        )
        eligible = [REPOSITORY + ":" + alias for alias in aliases]
        assert registry.pushed()[offset:] == [immutable, *eligible]
        assert result["latest_disposition"] == (
            "updated" if "latest" in aliases else "untouched"
        )
        assert all(
            registry.registry[reference] == digest
            for reference in [immutable, *eligible]
        )
        assert all(
            registry.registry[reference] == old
            for reference, old in before.items()
            if reference not in eligible
        )
        assert validate_receipt(result) == result
    assert registry.registry[LATEST] == "sha256:" + f"{5:064x}"
    assert registry.registry[REPOSITORY + ":batocera-v44"] == "sha256:" + f"{6:064x}"
    assert (
        registry.registry[REPOSITORY + ":batocera-v44-generic"]
        == "sha256:" + f"{3:064x}"
    )


def smoke_selection(
    *,
    publisher: publish.Publisher,
    registry: RegistryFixture,
    output: Path,
    retained: bool,
) -> tuple[dict[str, Json], Path, Path | None]:
    """Create an exact44 CLI selection, optionally behind a canonical43 overwrite."""
    selected = output / "attempt-cli44" if retained else output
    selected.mkdir(exist_ok=True)
    manifest = write_build(
        root=publisher.paths.root,
        output=selected,
        registry=registry,
        profile="batocera-v44-v3",
        worktree=True,
    )
    if not retained:
        return manifest, selected, None
    manifest["evidence_root"] = str(selected.relative_to(publisher.paths.root))
    (selected / "build-manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    index = output / "images" / ("b" * 64 + ".json")
    index.parent.mkdir()
    index.write_text(json.dumps(manifest), encoding="utf-8")
    canonical = publish.read_json(output / "build-manifest.json")
    canonical["image_id"] = "sha256:" + "7" * 64
    (output / "build-manifest.json").write_text(json.dumps(canonical), encoding="utf-8")
    (output / "publication-manifest.json").write_text(
        json.dumps(publication_receipt(image="sha256:" + "7" * 64)), encoding="utf-8"
    )
    return manifest, selected, index


def owned_github_command(*, directory: Path, fixture: Path, state: Path) -> None:
    """Fence the real CLI's GitHub argv inside a synthetic local process."""
    directory.mkdir()
    executable = directory / "gh"
    executable.write_text(
        f"#!{sys.executable}\n"
        "import runpy\nimport sys\n"
        f"sys.argv = [{str(fixture)!r}, {str(state)!r}, 'gh', *sys.argv[1:]]\n"
        f"runpy.run_path({str(fixture)!r}, run_name='__main__')\n",
        encoding="utf-8",
    )
    executable.chmod(0o700)


def registry_process_state(
    *, registry: RegistryFixture, manifest: dict[str, Json], output: Path, mode: str
) -> Path:
    """Stage the selected image and registry records for the owned CLI process."""
    state_path = output / "registry-process-state.json"
    state: dict[str, Json] = {
        "registry": record(registry.registry),
        "images": {
            str(manifest["local_image"]): IMAGE_ID,
            REPOSITORY + "@sha256:" + "0" * 64: "sha256:" + "9" * 64,
        },
        "labels": record(
            {
                IMAGE_ID: registry.image_labels,
                "sha256:" + "9" * 64: registry.labels["sha256:" + "9" * 64],
            }
        ),
        "digest": DIGEST,
        "fail_push": REPOSITORY + ":batocera-v44" if mode == "alias-failure" else None,
        "calls": [],
    }
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return state_path


@pytest.mark.parametrize("retained", [False, True])
@pytest.mark.parametrize(
    ("mode", "github_auth"),
    [
        ("success", False),
        ("alias-failure", False),
        ("dry-run", True),
        ("success", True),
        ("alias-failure", True),
    ],
)
def test_installed_publisher_cli_runs_through_owned_registry_processes(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    mode: str,
    *,
    retained: bool,
    github_auth: bool,
) -> None:
    """Exercise actual CLI, process argv and receipts without Docker or registry I/O."""
    publisher, registry, output = worktree_publication
    manifest, selected, index = smoke_selection(
        publisher=publisher, registry=registry, output=output, retained=retained
    )
    previous = (output / "publication-manifest.json").read_bytes() if retained else None
    state_path = registry_process_state(
        registry=registry, manifest=manifest, output=output, mode=mode
    )
    fixture = Path(__file__).with_name("publication_process_fixture.py")
    tools = output / "owned-tools"
    if github_auth and mode != "dry-run":
        owned_github_command(directory=tools, fixture=fixture, state=state_path)
    environment = {
        **os.environ,
        "DOCKER": shlex.join([sys.executable, str(fixture), str(state_path)]),
        "PATH": str(tools),
    }
    command = [
        sys.executable,
        "-m",
        "batocera_gow.host.publish",
        "--project-root",
        str(publisher.paths.root),
        "--working-tree",
    ]
    command.append("--github-auth" if github_auth else "--no-github-auth")
    if index is not None:
        command.extend(["--build-manifest", str(index)])
    if mode == "dry-run":
        (publisher.paths.root / "src/adapter.py").write_text(
            '"""Edited after the selected build."""\n', encoding="utf-8"
        )
        command.append("--dry-run")
    # Only the installed CLI and maintained owned fixture receive these arguments.
    completed = subprocess.run(  # noqa: S603
        command,
        cwd=publisher.paths.root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == (1 if mode == "alias-failure" else 0), (
        completed.stderr
    )
    final_state = publish.read_json(state_path)
    calls = [sequence(call) for call in sequence(final_state["calls"])]
    pushes = [call[-1] for call in calls if call[0] == "push"]
    immutable = REPOSITORY + ":" + str(manifest["local_image"]).split(":", 1)[1]
    credential_paths = sequence(final_state.get("credential_paths", []))
    if github_auth and mode != "dry-run":
        assert credential_paths
        assert all(not Path(str(path)).parent.exists() for path in credential_paths)
    else:
        assert credential_paths == []
        assert not any(call[0] == "gh" for call in calls)
    assert "example-credential" not in completed.stdout + completed.stderr
    if mode == "dry-run":
        assert pushes == []
        assert not (selected / "publication-manifest.json").exists()
        assert all(call[:2] == ["image", "inspect"] for call in calls)
    else:
        receipt = publish.read_json(selected / "publication-manifest.json")
        assert receipt["digest"] == DIGEST
        assert receipt["immutable_reference"] == immutable
        assert pushes[:3] == [
            immutable,
            REPOSITORY + ":batocera-v44-v3",
            REPOSITORY + ":batocera-v44",
        ]
        if mode == "success":
            assert pushes[-1] == LATEST
            assert validate_receipt(receipt)["latest_disposition"] == "updated"
        else:
            assert LATEST not in pushes
            assert receipt["status"] == "failed"
            assert receipt["failed_stage"] == REPOSITORY + ":batocera-v44"
    if retained:
        assert (output / "publication-manifest.json").read_bytes() == previous


@pytest.mark.parametrize(
    "field",
    [
        "source_tree",
        "recipient_directions",
        "preserved_notices",
        "dependency_directions",
    ],
)
def test_selected_source_omissions_refuse_read_only_before_auth_or_registry(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    field: str,
) -> None:
    """Missing selected legal directions cannot reach an expensive registry stage."""
    publisher, registry, output = publication
    source_path = publisher.paths.root / "build-assets/publication-sources.json"
    policy = publish.read_json(source_path)
    selections = record(policy["selections"])
    selected = record(selections["batocera-v43.1-generic"])
    selected.pop(field)
    selections["batocera-v43.1-generic"] = selected
    policy["selections"] = selections
    source_path.write_text(json.dumps(policy), encoding="utf-8")
    receipt = output / "publication-manifest.json"
    receipt.write_bytes(b"preserved previous receipt")
    with pytest.raises((ValueError, TypeError, OSError)):
        publisher.preflight()
    assert receipt.read_bytes() == b"preserved previous receipt"
    assert all(call[:3] == ("docker", "image", "inspect") for call in registry.calls)


def test_application_cannot_select_stock_only_source_admission(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """A stock-only role cannot let an application omit dependency directions."""
    publisher, registry, output = publication
    path = output / "build-manifest.json"
    manifest = publish.read_json(path)
    manifest["role"] = "stock-base"
    manifest["selection"] = record(profile_selection("batocera-v43.1-generic").record())
    path.write_text(json.dumps(manifest), encoding="utf-8")
    source_path = publisher.paths.root / "build-assets/publication-sources.json"
    sources = publish.read_json(source_path)
    entry = record(record(sources["selections"])["batocera-v43.1-generic"])
    del entry["dependency_directions"]
    sources["selections"] = {"batocera-v43.1-generic": entry}
    source_path.write_text(json.dumps(sources), encoding="utf-8")
    with pytest.raises(publish.DeliveryError, match="application role"):
        publisher.preflight()
    assert registry.calls == []
    assert not (output / "publication-manifest.json").exists()
