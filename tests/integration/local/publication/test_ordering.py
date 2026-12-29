"""Preserve selected application publication ordering behavior."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.publication import commands, operation, records
from batocera_gow.host.publication.policy import validate_receipt
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json, record, sequence
from tests.integration.local.publication.registry_fixtures import (
    BUILD_ID,
    DIGEST,
    IMAGE_ID,
    IMMUTABLE_REF,
    LATEST,
    POLICY,
    RELEASE43,
    RegistryFixture,
    write_build,
)


def test_maintenance_is_immutable_then_release_only(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    assert records.read_json(output / "publication-manifest.json") == result


def test_current_default_is_variant_release_then_latest(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
        with pytest.raises(commands.DeliveryError):
            publisher.publish(working_tree=worktree)
        assert registry.pushed() == []
        assert (
            records.read_json(output / "publication-manifest.json")["status"]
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    receipt = records.read_json(output / "publication-manifest.json")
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
    with pytest.raises(commands.DeliveryError):
        publisher.publish()
    failed = records.read_json(output / "publication-manifest.json")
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
    publication: tuple[operation.Publisher, RegistryFixture, Path],
    diagnostic: str,
) -> None:
    """Unknown/auth failures never authorize immutable replacement."""
    publisher, registry, output = publication
    registry.inspect_errors[IMMUTABLE_REF] = diagnostic
    with pytest.raises(commands.DeliveryError) as caught:
        publisher.publish()
    assert "secret" not in str(caught.value)
    assert registry.pushed() == []
    assert records.read_json(output / "publication-manifest.json")["status"] == "failed"


def test_registry_sequence_maintenance_variants_and_default_advance(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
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
                raise commands.DeliveryError(message)

        before = registry.registry.copy()
        offset = len(registry.pushed())
        selected = operation.Publisher(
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
