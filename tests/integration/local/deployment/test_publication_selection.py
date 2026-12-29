"""Retained immutable publication selection and complete provenance admission."""

import json
from pathlib import Path

import pytest

from batocera_gow.host.deployment.evidence import DeliverySelection
from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.remote_payload.json_data import record
from tests.integration.local.deployment.boundary_fixtures import (
    IMAGE_ID,
    TargetBoundary,
)
from tests.integration.local.publication.receipts import (
    publication_build,
    publication_receipt,
)


def test_published_remote_selects_digest_and_refuses_inconsistent_tag_evidence(
    local_remote: tuple[Remote, TargetBoundary, Path],
) -> None:
    """Published diagnostics use the manifest digest, never latest or config ID."""
    instance, target, output = local_remote
    instance.local = False
    repository = "ghcr.io/dafrenchyman/batocera-gow-full-x86"
    revision = "c" * 40
    manifest = publication_receipt(
        revision=revision, image=IMAGE_ID, digest="sha256:" + "d" * 64
    )
    (output / "build-manifest.json").write_text(
        json.dumps(publication_build(manifest)), encoding="utf-8"
    )
    path = output / "publication-manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert instance.request("inspect") == target.response
    assert target.requests[0]["image"] == repository + "@sha256:" + "d" * 64
    assert "local" not in target.requests[0]
    manifest["latest_disposition"] = "updated"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DeliveryError):
        instance.request("inspect")
    assert len(target.requests) == 1


def test_current_build_uses_retained_receipt_not_unrelated_canonical_publication(
    local_remote: tuple[Remote, TargetBoundary, Path],
) -> None:
    """Current builds follow retained evidence, not an old receipt filename."""
    instance, target, canonical = local_remote
    instance.local = False
    retained = canonical / "attempt-current44"
    retained.mkdir()
    receipt = publication_receipt(profile="batocera-v44-v3")
    build = publication_build(receipt)
    build["evidence_root"] = str(retained.relative_to(instance.paths.root))
    for directory in (canonical, retained):
        (directory / "build-manifest.json").write_text(
            json.dumps(build), encoding="utf-8"
        )
    (retained / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    old = json.dumps(publication_receipt(image="sha256:" + "7" * 64))
    (canonical / "publication-manifest.json").write_text(old, encoding="utf-8")
    assert instance.request("inspect") == target.response
    assert target.requests[0]["release"] == "44"
    assert record(target.requests[0]["publication"])["image_id"] == IMAGE_ID
    assert (canonical / "publication-manifest.json").read_text(encoding="utf-8") == old


@pytest.mark.parametrize(
    "damage",
    [
        "none",
        "index-mismatch",
        "index-status",
        "missing-receipt",
        "receipt-other-image",
    ],
)
def test_explicit_retained_build_selects_matching_publication_after_canonical_overwrite(
    local_remote: tuple[Remote, TargetBoundary, Path], damage: str
) -> None:
    """A retained44 request never silently switches to canonical43 or rebuilds."""
    instance, target, canonical = local_remote
    retained = canonical / "attempt-retained44"
    retained.mkdir()
    receipt = publication_receipt(profile="batocera-v44-v3")
    build = publication_build(receipt)
    build["evidence_root"] = str(retained.relative_to(instance.paths.root))
    (retained / "build-manifest.json").write_text(json.dumps(build), encoding="utf-8")
    (retained / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    index = canonical / "images" / ("b" * 64 + ".json")
    index.parent.mkdir()
    index.write_text(json.dumps(build), encoding="utf-8")
    other = publication_receipt(image="sha256:" + "7" * 64)
    (canonical / "build-manifest.json").write_text(
        json.dumps(publication_build(other)), encoding="utf-8"
    )
    (canonical / "publication-manifest.json").write_text(
        json.dumps(other), encoding="utf-8"
    )
    previous = (canonical / "publication-manifest.json").read_bytes()
    if damage == "index-mismatch":
        index.write_text(
            json.dumps({**build, "image_id": "sha256:" + "6" * 64}), encoding="utf-8"
        )
    elif damage == "index-status":
        index.write_text(json.dumps({**build, "status": "failed"}), encoding="utf-8")
    elif damage == "missing-receipt":
        (retained / "publication-manifest.json").unlink()
    elif damage == "receipt-other-image":
        (retained / "publication-manifest.json").write_text(
            json.dumps(other), encoding="utf-8"
        )

    def prepare() -> None:
        selected = Remote(
            transport=target,
            paths=instance.paths,
            runner=instance.run,
            content_roots=instance.content_roots,
            selection=DeliverySelection(build_manifest=index),
        )
        selected.prepare()

    if damage == "none":
        prepare()
        assert target.requests[0]["release"] == "44"
        assert record(target.requests[0]["publication"])["image_id"] == IMAGE_ID
        assert (retained / "remote-preparation.json").is_file()
    else:
        with pytest.raises(DeliveryError):
            prepare()
        assert target.requests == []
    assert (canonical / "publication-manifest.json").read_bytes() == previous
    assert not (canonical / "remote-preparation.json").exists()


@pytest.mark.parametrize(
    "field",
    [
        "schema",
        "status",
        "source_kind",
        "build_id",
        "adapter_revision",
        "release",
        "cpu_variant",
        "display_backend",
        "image_id",
        "immutable_reference",
        "digest",
        "immutable_status",
        "aliases",
        "latest_disposition",
        "input_sha256",
        "input_md5",
        "policy",
        "published_default",
    ],
)
def test_missing_receipt_provenance_refuses_before_remote_request(
    local_remote: tuple[Remote, TargetBoundary, Path], field: str
) -> None:
    """Complete matching evidence is required; no old receipt shape is accepted."""
    instance, target, output = local_remote
    instance.local = False
    receipt = publication_receipt()
    (output / "build-manifest.json").write_text(
        json.dumps(publication_build(receipt)), encoding="utf-8"
    )
    del receipt[field]
    (output / "publication-manifest.json").write_text(
        json.dumps(receipt), encoding="utf-8"
    )
    with pytest.raises(DeliveryError):
        instance.prepare()
    assert target.requests == []
