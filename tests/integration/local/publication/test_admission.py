"""Preserve selected application publication admission behavior."""

import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.publication import admission, commands, operation, records
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import record
from batocera_gow.host.remote_payload.privacy import sanitize
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.publication.registry_fixtures import (
    DIGEST,
    RELEASE43,
    RegistryFixture,
    write_build,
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
    worktree_publication: tuple[operation.Publisher, RegistryFixture, Path], field: str
) -> None:
    """A source/image identity string alone does not authorize publication."""
    publisher, registry, output = worktree_publication
    manifest = records.read_json(output / "build-manifest.json")
    manifest[field] = None
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises((commands.DeliveryError, TypeError, ValueError)):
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
    publication: tuple[operation.Publisher, RegistryFixture, Path], field: str
) -> None:
    """The loaded candidate must agree with build provenance, not just image name."""
    publisher, registry, _output = publication
    registry.image_labels[field] = "disagrees"
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    assert registry.pushed() == []
    assert not any(call[:2] == ("docker", "manifest") for call in registry.calls)


@pytest.mark.parametrize("damage", ["wrong-selection", "missing-selection"])
def test_staged_config_changes_do_not_retarget_selected_image(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    worktree_publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    publication: tuple[operation.Publisher, RegistryFixture, Path], failure: str
) -> None:
    """A publication never guesses a different source kind or rebuilds missing input."""
    publisher, registry, output = publication
    if failure == "missing-stock":
        (output / "stock-manifest.json").unlink()
    else:
        write_build(
            root=publisher.paths.root, output=output, registry=registry, worktree=True
        )
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    assert registry.pushed() == []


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
    "field",
    [
        "source_tree",
        "recipient_directions",
        "preserved_notices",
        "dependency_directions",
    ],
)
def test_selected_source_omissions_refuse_read_only_before_auth_or_registry(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
    field: str,
) -> None:
    """Missing selected legal directions cannot reach an expensive registry stage."""
    publisher, registry, output = publication
    source_path = publisher.paths.root / "build-assets/publication-sources.json"
    policy = records.read_json(source_path)
    selections = record(policy["selections"])
    selected = record(selections["batocera-v43.1-generic"])
    selected.pop(field)
    selections["batocera-v43.1-generic"] = selected
    policy["selections"] = selections
    source_path.write_text(json.dumps(policy), encoding="utf-8")
    receipt = output / "publication-manifest.json"
    receipt.write_bytes(b"preserved previous receipt")
    with pytest.raises((ValueError, TypeError, OSError)):
        admission.application_preflight(
            paths=publisher.paths, output=publisher.output, runner=publisher.run
        )
    assert receipt.read_bytes() == b"preserved previous receipt"
    assert all(call[:3] == ("docker", "image", "inspect") for call in registry.calls)


def test_application_cannot_select_stock_only_source_admission(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
) -> None:
    """A stock-only role cannot let an application omit dependency directions."""
    publisher, registry, output = publication
    path = output / "build-manifest.json"
    manifest = records.read_json(path)
    manifest["role"] = "stock-base"
    manifest["selection"] = record(profile_selection("batocera-v43.1-generic").record())
    path.write_text(json.dumps(manifest), encoding="utf-8")
    source_path = publisher.paths.root / "build-assets/publication-sources.json"
    sources = records.read_json(source_path)
    entry = record(record(sources["selections"])["batocera-v43.1-generic"])
    del entry["dependency_directions"]
    sources["selections"] = {"batocera-v43.1-generic": entry}
    source_path.write_text(json.dumps(sources), encoding="utf-8")
    with pytest.raises(commands.DeliveryError, match="application role"):
        admission.application_preflight(
            paths=publisher.paths, output=publisher.output, runner=publisher.run
        )
    assert registry.calls == []
    assert not (output / "publication-manifest.json").exists()
