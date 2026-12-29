"""Preserve selected application publication policy behavior."""

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from batocera_gow.host.publication import admission, cli, commands, operation, records
from batocera_gow.host.publication.policy import alias_plan
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from tests.integration.local.publication.registry_fixtures import (
    BUILD_ID,
    DIGEST,
    LATEST,
    POLICY,
    RegistryFixture,
    write_build,
)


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
    publication: tuple[operation.Publisher, RegistryFixture, Path], damage: str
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
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    assert registry.pushed() == []
    assert not any(call[:2] == ("docker", "tag") for call in registry.calls)
    assert records.read_json(output / "publication-manifest.json")["status"] == "failed"


@pytest.mark.parametrize(
    "damage", ["none", "missing-build", "wrong-build", "wrong-revision"]
)
def test_modern_worktree_default_requires_complete_matching_source_provenance(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
        with pytest.raises(commands.DeliveryError):
            publisher.publish()
        assert registry.pushed() == []


@pytest.mark.parametrize("phase", ["eligibility", "immutable"])
def test_advancing_latest_stops_stale_publication_without_mutating_aliases(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    receipt = records.read_json(output / "publication-manifest.json")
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    admission.validate_build(paths=publisher.paths, output=output, runner=registry)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "batocera-gow-publish",
            "--no-chunked",
            "--project-root",
            str(publisher.paths.root),
        ],
    )
    monkeypatch.setattr(cli, "SystemRunner", lambda _paths, _environment: registry)
    assert cli.main() == 1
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
    release: str,
) -> None:
    """Simulated alias policy does not admit unimplemented runtime selections."""
    publisher, registry, output = publication
    path = output / "build-manifest.json"
    manifest = records.read_json(path)
    manifest.update(
        release=release, cpu_variant="generic", display_backend="stock-labwc"
    )
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    assert registry.calls == []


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
    publication: tuple[operation.Publisher, RegistryFixture, Path], damage: str
) -> None:
    """The accepted seed can precede44 despite lacking modern selection labels."""
    publisher, registry, output = publication
    policy = records.read_json(
        Path(__file__).resolve().parents[4] / "build-assets/publication-policy.json"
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
        with pytest.raises((commands.DeliveryError, ValueError, TypeError)):
            publisher.publish()
        assert registry.pushed() == []
