"""Immutable-first publication and nonsecret process/diagnostic boundaries."""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host import publish
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record
from batocera_gow.host.remote_payload.privacy import sanitize
from batocera_gow.provenance import (
    INPUT_FILES,
    INPUT_ROOTS,
    declared_inputs,
    tree_source,
)

SHA = "a" * 40
IMAGE_ID = "sha256:" + "b" * 64
DIGEST = "sha256:" + "c" * 64
SHA_REF = REPOSITORY + ":sha-" + SHA
LATEST = REPOSITORY + ":latest"


class RegistryFixture:
    """Content-addressed external registry model with deliberate failure points."""

    def __init__(self) -> None:
        """Start with an empty registry and no injected process failures."""
        self.calls: list[tuple[str, ...]] = []
        self.tags: dict[str, str] = {}
        self.registry: dict[str, str] = {}
        self.dirty: bool = False
        self.fail_push: str | None = None
        self.wrong_latest: bool = False

    def __call__(
        self, args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        """Model registry/Git process output without touching either real service."""
        assert stdin is None
        del (
            check
        )  # The fixture models failures explicitly rather than subprocess policy.
        self.calls.append(tuple(args))
        command = list(args)
        value = ""
        if command[:2] == ["git", "rev-parse"]:
            value = SHA
        elif command[:2] == ["git", "status"]:
            value = " M source.py" if self.dirty else ""
        elif command[:3] == ["docker", "image", "inspect"]:
            value = self.tags.get(command[-1], IMAGE_ID)
        elif command[:3] == ["docker", "manifest", "inspect"]:
            if command[-1] not in self.registry:
                return subprocess.CompletedProcess(command, 1, "", "manifest unknown")
            value = json.dumps({"Descriptor": {"digest": self.registry[command[-1]]}})
        elif command[:2] == ["docker", "tag"]:
            self.tags[command[-1]] = command[-2]
        elif command[:2] == ["docker", "push"]:
            if command[-1] == self.fail_push:
                message = "push failed"
                raise publish.DeliveryError(message)
            self.registry[command[-1]] = (
                "sha256:" + "d" * 64
                if command[-1] == LATEST and self.wrong_latest
                else DIGEST
            )
        elif command[:2] != ["docker", "pull"]:
            raise AssertionError(command)
        return subprocess.CompletedProcess(command, 0, value, "")


@pytest.fixture
def publication(tmp_path: Path) -> tuple[publish.Publisher, RegistryFixture, Path]:
    """Supply real owned artifacts and a replaceable external process boundary."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    manifest: dict[str, Json] = {
        "status": "success",
        "adapter_revision": SHA,
        "local_image": "batocera-gow-full-experiment:sha-" + SHA,
        "image_id": IMAGE_ID,
        "inventory_verified": True,
        "release": "43.1",
    }
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (output / "stock-manifest.json").write_text("{}", encoding="utf-8")
    registry = RegistryFixture()
    return publish.Publisher(ProjectPaths(tmp_path), output, registry), registry, output


def test_publication_is_immutable_first_and_records_matching_digests(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """Both tags select the verified image and success follows digest agreement."""
    publisher, registry, output = publication
    result = publisher.publish()
    assert [call[-1] for call in registry.calls if call[:2] == ("docker", "push")] == [
        SHA_REF,
        LATEST,
    ]
    assert all(
        call[-2] == IMAGE_ID for call in registry.calls if call[:2] == ("docker", "tag")
    )
    assert registry.registry[SHA_REF] == registry.registry[LATEST]
    assert result is not None
    assert result["digest"] == DIGEST
    assert (
        json.loads((output / "publication-manifest.json").read_text(encoding="utf-8"))
        == result
    )


@pytest.fixture
def worktree_publication(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> tuple[publish.Publisher, RegistryFixture, Path]:
    """Record canonical source and staged runtime evidence without a Git commit."""
    publisher, registry, output = publication
    root = publisher.paths.root
    for name in INPUT_ROOTS:
        (root / name).mkdir(parents=True)
    for name in INPUT_FILES:
        (root / name).write_text(name + "\n", encoding="utf-8")
    (root / "src/adapter.py").write_text('"""Adapter input."""\n', encoding="utf-8")
    runtime = output / "runtime"
    runtime.mkdir()
    (runtime / "adapter.py").write_text('"""Staged runtime."""\n', encoding="utf-8")
    inputs = declared_inputs(root)
    manifest = publish.read_json(output / "build-manifest.json")
    manifest.update(
        source_kind="worktree",
        source_sha256=inputs["sha256"],
        adapter_revision="worktree-sha256:" + inputs["sha256"],
        local_image="batocera-gow-full-experiment:worktree-" + inputs["sha256"],
        declared_inputs=record(inputs),
        runtime_inputs=record(tree_source(runtime)),
    )
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    registry.dirty = True
    return publisher, registry, output


def test_worktree_publication_uses_content_identity_without_git(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """Validate current worktree inputs before immutable-first publication."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    immutable = REPOSITORY + ":worktree-" + str(manifest["source_sha256"])
    result = publisher.publish(working_tree=True)
    assert result is not None
    assert result["adapter_revision"] == manifest["adapter_revision"]
    assert result["sha_reference"] == immutable
    assert result["latest_reference"] == LATEST
    assert result["image_id"] == IMAGE_ID
    assert result["digest"] == DIGEST
    assert [call[-1] for call in registry.calls if call[:2] == ("docker", "push")] == [
        immutable,
        LATEST,
    ]
    assert registry.registry[immutable] == registry.registry[LATEST]
    assert not any(call[0] == "git" for call in registry.calls)
    assert (
        json.loads((output / "publication-manifest.json").read_text(encoding="utf-8"))
        == result
    )


def test_worktree_publication_requires_explicit_opt_in(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """A worktree build never silently replaces the clean committed default."""
    publisher, registry, output = worktree_publication
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert registry.calls == []
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize("drift", ["content", "mode", "addition", "removal"])
def test_worktree_declared_input_drift_prevents_publication(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    drift: str,
) -> None:
    """Content, executable modes and complete membership remain part of provenance."""
    publisher, registry, output = worktree_publication
    source = publisher.paths.root / "src/adapter.py"
    if drift == "content":
        source.write_text('"""Changed source."""\n', encoding="utf-8")
    elif drift == "mode":
        source.chmod(source.stat().st_mode ^ 0o100)
    elif drift == "addition":
        source.with_name("new.py").write_text('"""New source."""\n', encoding="utf-8")
    else:
        source.unlink()
    with pytest.raises(publish.DeliveryError, match="declared build inputs"):
        publisher.publish(working_tree=True)
    assert registry.calls == []
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize("evidence", ["declared_inputs", "runtime_inputs"])
def test_worktree_provenance_requires_exact_records_not_only_digest(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    evidence: str,
) -> None:
    """An unchanged recorded digest cannot hide missing canonical input entries."""
    publisher, registry, output = worktree_publication
    path = output / "build-manifest.json"
    manifest = publish.read_json(path)
    entries = record(manifest[evidence])
    entries["entries"] = {}
    manifest[evidence] = entries
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(publish.DeliveryError, match="inputs no longer match"):
        publisher.publish(working_tree=True)
    assert registry.calls == []
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize("drift", ["content", "mode", "missing", "symlink"])
def test_worktree_staged_runtime_drift_prevents_publication(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    drift: str,
) -> None:
    """Staged runtime must still match the actual tree verified by the builder."""
    publisher, registry, output = worktree_publication
    runtime = output / "runtime/adapter.py"
    if drift == "content":
        runtime.write_text('"""Changed runtime."""\n', encoding="utf-8")
    elif drift == "mode":
        runtime.chmod(runtime.stat().st_mode ^ 0o100)
    elif drift == "missing":
        runtime.unlink()
        runtime.parent.rmdir()
    else:
        runtime.unlink()
        runtime.symlink_to(publisher.paths.root / "src/adapter.py")
    with pytest.raises(publish.DeliveryError, match="staged runtime"):
        publisher.publish(working_tree=True)
    assert registry.calls == []
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_kind", "git"),
        ("source_sha256", "not-a-sha256"),
        ("source_sha256", None),
        ("adapter_revision", SHA),
        ("adapter_revision", "worktree-sha256:" + "e" * 64),
        ("local_image", "batocera-gow-full-experiment:sha-" + SHA),
        ("local_image", "batocera-gow-full-experiment:worktree-" + "e" * 64),
        ("image_id", "sha256:" + "e" * 64),
        ("image_id", "invalid-image-id"),
        ("inventory_verified", False),
        ("release", "42"),
        ("status", "failed"),
        ("declared_inputs", None),
        ("runtime_inputs", None),
    ],
)
def test_worktree_invalid_build_identity_never_reaches_registry(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    field: str,
    value: Json,
) -> None:
    """Opt-in does not relax source, stock-verification or exact-image checks."""
    publisher, registry, output = worktree_publication
    path = output / "build-manifest.json"
    manifest = publish.read_json(path)
    manifest[field] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(publish.DeliveryError):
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
    assert not any(call[0] == "git" for call in registry.calls)
    assert not (output / "publication-manifest.json").exists()


def test_worktree_coherent_but_wrong_source_fingerprint_is_refused(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """Matching identity strings alone cannot substitute for current declared inputs."""
    publisher, registry, output = worktree_publication
    path = output / "build-manifest.json"
    manifest = publish.read_json(path)
    digest = "e" * 64
    manifest.update(
        source_sha256=digest,
        adapter_revision="worktree-sha256:" + digest,
        local_image="batocera-gow-full-experiment:worktree-" + digest,
    )
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(publish.DeliveryError, match="declared build inputs"):
        publisher.publish(working_tree=True)
    assert registry.calls == []


def test_worktree_retagged_local_image_is_refused(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """The right local tag must still resolve to the stock-verified image ID."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    registry.tags[str(manifest["local_image"])] = "sha256:" + "e" * 64
    with pytest.raises(publish.DeliveryError, match="local image"):
        publisher.publish(working_tree=True)
    assert registry.registry == {}
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize("existing", ["same-image", "different-image"])
def test_worktree_immutable_existing_tag_is_never_replaced(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    existing: str,
) -> None:
    """Content-addressed tags reuse matching images and refuse image collisions."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    immutable = REPOSITORY + ":worktree-" + str(manifest["source_sha256"])
    registry.registry[immutable] = DIGEST
    registry.tags[immutable] = (
        IMAGE_ID if existing == "same-image" else "sha256:" + "e" * 64
    )
    if existing == "same-image":
        publisher.publish(working_tree=True)
        assert [
            call[-1] for call in registry.calls if call[:2] == ("docker", "push")
        ] == [LATEST]
    else:
        with pytest.raises(publish.DeliveryError, match="immutable source tag"):
            publisher.publish(working_tree=True)
        assert not any(
            call[:2] in {("docker", "push"), ("docker", "tag")}
            for call in registry.calls
        )
        assert not (output / "publication-manifest.json").exists()
    assert registry.registry[immutable] == DIGEST


@pytest.mark.parametrize("failure", ["latest-push", "latest-digest"])
def test_worktree_latest_failure_reports_published_immutable_image(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    failure: str,
) -> None:
    """Retain the immutable reference but remove stale success after latest fails."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    immutable = REPOSITORY + ":worktree-" + str(manifest["source_sha256"])
    success = output / "publication-manifest.json"
    success.write_text('{"status":"success"}', encoding="utf-8")
    registry.fail_push = LATEST if failure == "latest-push" else None
    registry.wrong_latest = failure == "latest-digest"
    with pytest.raises(publish.DeliveryError) as caught:
        publisher.publish(working_tree=True)
    assert immutable + "@" + DIGEST in str(caught.value)
    assert "latest publication incomplete" in str(caught.value)
    assert registry.registry[immutable] == DIGEST
    assert not success.exists()


@pytest.mark.parametrize("changed_area", ["declared", "staged"])
def test_worktree_drift_during_upload_cannot_promote_latest(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    changed_area: str,
) -> None:
    """Keep the immutable upload but refuse promotion after source or stage edits."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    immutable = REPOSITORY + ":worktree-" + str(manifest["source_sha256"])
    target = (
        publisher.paths.root / "src/adapter.py"
        if changed_area == "declared"
        else output / "runtime/adapter.py"
    )

    def upload_with_edit(
        args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        result = registry(args, stdin=stdin, check=check)
        if list(args[:2]) == ["docker", "push"] and args[-1] == immutable:
            target.write_text('"""Edited during upload."""\n', encoding="utf-8")
        return result

    publisher.run = upload_with_edit
    with pytest.raises(publish.DeliveryError, match="latest publication incomplete"):
        publisher.publish(working_tree=True)
    assert registry.registry[immutable] == DIGEST
    assert LATEST not in registry.registry
    assert not (output / "publication-manifest.json").exists()


def test_worktree_dry_run_is_local_and_preserves_existing_publication(
    worktree_publication: tuple[publish.Publisher, RegistryFixture, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Planning validates local worktree identity without any registry activity."""
    publisher, registry, output = worktree_publication
    manifest = publish.read_json(output / "build-manifest.json")
    immutable = REPOSITORY + ":worktree-" + str(manifest["source_sha256"])
    success = output / "publication-manifest.json"
    previous = '{"status":"success"}\n'
    success.write_text(previous, encoding="utf-8")
    assert publisher.publish(working_tree=True, dry_run=True) is None
    assert capsys.readouterr().out.splitlines() == [immutable, LATEST]
    assert all(call[:3] == ("docker", "image", "inspect") for call in registry.calls)
    assert success.read_text(encoding="utf-8") == previous
    assert registry.registry == {}


@pytest.mark.parametrize(
    "repository",
    [
        "ghcr.io/dafrenchyman/batocera-gow",
        "ghcr.io/dafrenchyman/batocera-gow-full-experiment",
    ],
)
def test_old_repository_refused_before_external_commands(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    repository: str,
) -> None:
    """An operator override cannot publish into either former repository."""
    publisher, registry, _ = publication
    with pytest.raises(publish.DeliveryError):
        publisher.publish(repository=repository)
    assert registry.calls == []


def test_missing_stock_artifact_or_dirty_source_cannot_publish(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """Both required build evidence and matching clean source gate any push."""
    publisher, registry, output = publication
    (output / "stock-manifest.json").unlink()
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    (output / "stock-manifest.json").write_text("{}", encoding="utf-8")
    registry.dirty = True
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert not any(call[:2] == ("docker", "push") for call in registry.calls)


def test_immutable_conflict_never_mutates_tags(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """An existing SHA with different config identity refuses even latest changes."""
    publisher, registry, _ = publication
    registry.registry[SHA_REF], registry.tags[SHA_REF] = DIGEST, "sha256:" + "e" * 64
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    assert not any(
        call[:2] in {("docker", "push"), ("docker", "tag")} for call in registry.calls
    )


def test_identical_immutable_tag_is_reused(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
) -> None:
    """An existing matching immutable tag is not repushed."""
    publisher, registry, _ = publication
    registry.registry[SHA_REF], registry.tags[SHA_REF] = DIGEST, IMAGE_ID
    publisher.publish()
    assert [call[-1] for call in registry.calls if call[:2] == ("docker", "push")] == [
        LATEST
    ]


@pytest.mark.parametrize("failure", ["sha", "latest", "digest"])
def test_partial_failure_never_records_false_success(
    publication: tuple[publish.Publisher, RegistryFixture, Path], failure: str
) -> None:
    """Failed SHA, latest push and differing digest remain incomplete publication."""
    publisher, registry, output = publication
    registry.fail_push = (
        SHA_REF if failure == "sha" else LATEST if failure == "latest" else None
    )
    registry.wrong_latest = failure == "digest"
    with pytest.raises(publish.DeliveryError):
        publisher.publish()
    if failure == "sha":
        assert LATEST not in registry.tags
    else:
        assert SHA_REF in registry.registry
    assert not (output / "publication-manifest.json").exists()


def test_dry_run_has_no_mutation_or_credentials(
    publication: tuple[publish.Publisher, RegistryFixture, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Local planning prints references only and performs no registry writes."""
    publisher, registry, output = publication
    monkeypatch.setenv("GH_TOKEN", "secret-token-value")
    publisher.publish(dry_run=True)
    printed = capsys.readouterr().out
    assert printed.splitlines() == [SHA_REF, LATEST]
    assert "secret-token-value" not in printed
    assert not any(
        call[:2] in {("docker", "tag"), ("docker", "push"), ("docker", "login")}
        for call in registry.calls
    )
    assert registry.registry == {}
    assert not (output / "publication-manifest.json").exists()


def test_registry_authentication_failure_is_not_absence() -> None:
    """Authentication failures cannot authorize replacing an immutable tag."""

    def unavailable(
        args: Sequence[str], *, stdin: str | None = None, check: bool = True
    ) -> subprocess.CompletedProcess[str]:
        assert stdin is None
        assert check is False
        return subprocess.CompletedProcess(args, 1, "", "unauthorized TOKEN=secret")

    with pytest.raises(publish.DeliveryError) as caught:
        publish.registry_digest(SHA_REF, unavailable)
    assert "secret" not in str(caught.value)


def test_diagnostics_redact_secrets_but_retain_safe_lines() -> None:
    """Sensitive keys and complete sensitive lines never reach persisted diagnostics."""
    value = record(
        sanitize(
            {
                "logs": (
                    "frontend started\nAES_key=secret\n"
                    "Authorization: Bearer private\ncontroller ready"
                ),
                "access_token": "private",
            }
        )
    )
    assert "access_token" not in value
    assert "secret" not in str(value["logs"])
    assert "private" not in str(value["logs"])
    assert "controller ready" in str(value["logs"])
