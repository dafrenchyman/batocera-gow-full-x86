"""Retained publication metadata never invents a current local image role."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.output.image_target import read_record
from batocera_gow.host.output.records import atomic_record
from batocera_gow.host.publication.policy import alias_plan, validate_receipt
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.json_data import Json
from batocera_gow.host.remote_payload.json_data import record as json_record
from tests.integration.local.cleanup.image_fixtures import (
    ImageStore,
    actual_image,
    image_build,
    image_cleanup,
)


def publication_metadata(manifest: Mapping[str, object]) -> dict[str, Json]:
    """Construct internally valid protocol metadata, not registry qualification."""
    original = json_record(manifest)
    policy: dict[str, Json] = {
        "releases": [
            {"release": "43.1", "default_variant": "generic"},
            {"release": "44", "default_variant": "v3"},
        ],
    }
    digest = "sha256:" + "d" * 64
    receipt: dict[str, Json] = {
        **{
            key: original[key]
            for key in (
                "release",
                "cpu_variant",
                "display_backend",
                "adapter_revision",
                "source_kind",
                "build_id",
                "input_sha256",
                "input_md5",
                "image_id",
            )
        },
        "schema": 2,
        "status": "success",
        "immutable_reference": REPOSITORY
        + ":batocera-v"
        + str(original["release"])
        + "-"
        + str(original["cpu_variant"])
        + "-build-"
        + str(original["build_id"]),
        "digest": digest,
        "immutable_status": "published",
        "policy": policy,
        "published_default": {
            **{
                key: original[key]
                for key in (
                    "release",
                    "cpu_variant",
                    "display_backend",
                    "adapter_revision",
                    "input_sha256",
                    "image_id",
                )
            },
            "digest": digest,
        },
        "aliases": [
            {"reference": reference, "status": "verified", "digest": digest}
            for reference in alias_plan(original, policy)
        ],
        "latest_disposition": "updated",
        "failed_stage": None,
    }
    return validate_receipt(receipt)


def test_historical_publication_is_metadata_not_a_perpetual_local_image_role(
    tmp_path: Path,
) -> None:
    """Retire an obsolete image without erasing its valid retained consumer records."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    directory = tmp_path / str(old["evidence_root"])
    receipt = publication_metadata(old)
    atomic_record(directory / "publication-manifest.json", receipt)
    records = {
        path: path.read_bytes()
        for path in (
            directory / "build-manifest.json",
            directory / "publication-manifest.json",
            directory / "verification-tiny/inventory-verification.json",
            directory / "verification-tiny/image-config.json",
        )
    }
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    store.intent = (
        tmp_path / "output/gow-full-x86/image-retirement" / ("a" * 64 + ".intent.json")
    )
    cleanup = image_cleanup(tmp_path, store)
    assert cleanup.apply()["status"] == "complete"
    assert str(old["image_id"]) not in store.images
    assert str(current["image_id"]) in store.images
    assert all(path.read_bytes() == content for path, content in records.items())
    assert (
        validate_receipt(read_record(directory / "publication-manifest.json"))
        == receipt
    )


def test_disagreeing_publication_metadata_refuses_before_retirement(
    tmp_path: Path,
) -> None:
    """Do not turn an inconsistent retained publication into deletion authority."""
    old = image_build(tmp_path, ordinal="a")
    current = image_build(tmp_path, ordinal="b")
    atomic_record(tmp_path / "output/gow-full-x86/build-manifest.json", current)
    receipt = publication_metadata(old)
    receipt["build_id"] = str(current["build_id"])
    atomic_record(
        tmp_path / str(old["evidence_root"]) / "publication-manifest.json", receipt
    )
    store = ImageStore()
    store.images = {
        str(value["image_id"]): actual_image(tmp_path, value)
        for value in (old, current)
    }
    cleanup = image_cleanup(tmp_path, store)
    with pytest.raises(ValueError, match="publication metadata disagrees"):
        cleanup.preview()
    assert str(old["image_id"]) in store.images
    assert not (cleanup.output.output / "image-retirement").exists()
