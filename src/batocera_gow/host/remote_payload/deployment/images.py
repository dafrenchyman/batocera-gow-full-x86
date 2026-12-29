"""Immutable deployment image references and publication provenance admission."""

import re

from batocera_gow.host.publication.policy import validate_receipt
from batocera_gow.host.remote_payload.contracts import REPOSITORY
from batocera_gow.host.remote_payload.deployment.process import (
    RemoteError,
    docker,
    fail,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.runtime.selection import ImageSelection


def publication_request(request: dict[str, Json]) -> dict[str, Json]:
    """Validate the shipped receipt and its agreement with actual request fields."""
    try:
        receipt = validate_receipt(request.get("publication"), committed_only=True)
        selection = ImageSelection.from_record(receipt)
        expected: dict[str, Json] = {
            **selection.record(),
            "adapter_revision": receipt["adapter_revision"],
            "build_id": receipt["build_id"],
            "image": REPOSITORY + "@" + text(receipt["digest"]),
        }
        if request.get("action") == "prepare":
            expected["image_id"] = receipt["image_id"]
    except (KeyError, TypeError, ValueError) as error:
        message = "invalid or mismatched publication evidence"
        raise RemoteError(message) from error
    if any(request.get(key) != value for key, value in expected.items()):
        message = "invalid or mismatched publication evidence"
        raise RemoteError(message)
    return receipt


def pull_publication(request: dict[str, Json], image: str) -> None:
    """Pin immutable digest/config evidence without consulting today's aliases."""
    receipt = publication_request(request)
    reference = text(receipt["immutable_reference"])
    docker("pull", reference)
    inspected = record(sequence(decode(docker("image", "inspect", reference)))[0])
    if (
        image not in sequence(inspected.get("RepoDigests", []))
        or inspected.get("Id") != receipt["image_id"]
    ):
        fail("remote pull digest differs from verified publication")
    docker("pull", image)


def validate_prepared_image(actual: dict[str, Json], request: dict[str, Json]) -> None:
    """Require exact image identity and local adapter ownership/revision labels."""
    selection = ImageSelection.from_record(request)
    labels = record(record(actual.get("Config", {})).get("Labels") or {})
    if (
        labels.get("org.opencontainers.image.version") != selection.release
        or labels.get("io.gow.full-x86.cpu-variant") != selection.cpu_variant
        or labels.get("io.gow.full-x86.display-backend") != selection.display_backend
    ):
        fail("loaded image selection differs from verified profile")
    if request.get("local") is True:
        labels = record(record(actual.get("Config", {})).get("Labels") or {})
        if labels.get("io.gow.full-x86.experimental") != "true" or labels.get(
            "org.opencontainers.image.revision"
        ) != request.get("adapter_revision"):
            fail("loaded image is not the verified experimental adapter")
        if labels.get("io.gow.full-x86.build-id") != request.get("build_id"):
            fail("loaded image is not the verified experimental adapter")
    else:
        receipt = publication_request(request)
        expected = {
            "org.opencontainers.image.revision": receipt["adapter_revision"],
            "io.gow.full-x86.source.kind": receipt["source_kind"],
            "io.gow.full-x86.input.sha256": receipt["input_sha256"],
            "io.gow.full-x86.input.md5": receipt["input_md5"],
            "io.gow.full-x86.build-id": receipt["build_id"],
        }
        if any(labels.get(key) != value for key, value in expected.items()):
            fail("loaded image publication provenance disagrees")


def image_reference(request: dict[str, Json]) -> str:
    """Require an immutable local ID or the dedicated repository digest."""
    image = text(request.get("image", ""))
    pattern = (
        r"sha256:[0-9a-f]{64}"
        if request.get("local") is True
        else re.escape(REPOSITORY) + r"@sha256:[0-9a-f]{64}"
    )
    if not re.fullmatch(pattern, image):
        fail("invalid experimental image identity")
    return image
