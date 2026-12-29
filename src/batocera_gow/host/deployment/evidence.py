"""Admit selected exact build and committed publication evidence for deployment."""

import re
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.publication.policy import validate_receipt
from batocera_gow.host.publication.records import read_json
from batocera_gow.host.remote_payload.json_data import Json, text
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA
from batocera_gow.runtime.selection import ImageSelection


def build_artifact(output: Path) -> dict[str, Json]:
    """Require the verified immutable committed or worktree build manifest."""
    value = read_json(output / "build-manifest.json")
    revision = text(value.get("adapter_revision", ""))
    source_kind = value.get("source_kind", "git")
    try:
        selection = ImageSelection.from_record(value)
    except ValueError as error:
        message = "a verified experimental build manifest is required"
        raise DeliveryError(message) from error
    source_valid = (source_kind == "worktree" and revision == "worktree") or (
        source_kind == "git" and bool(re.fullmatch("[0-9a-f]{40}", revision))
    )
    build_id = text(value.get("build_id", ""))
    source_valid = source_valid and bool(re.fullmatch("[0-9a-f]{32}", build_id))
    expected_tag = selection.immutable_tag(build_id) if source_valid else ""
    if (
        value.get("schema") != BUILD_MANIFEST_SCHEMA
        or value.get("status") != "success"
        or value.get("inventory_verified") is not True
        or not source_valid
        or not re.fullmatch("sha256:[0-9a-f]{64}", text(value.get("image_id", "")))
        or value.get("local_image") != "batocera-gow-full-experiment:" + expected_tag
    ):
        message = (
            "a verified experimental build manifest is required for local deployment"
        )
        raise DeliveryError(message)
    return value


def publication(output: Path, *, project_root: Path) -> dict[str, Json]:
    """Require complete committed publication bound to the selected exact build."""
    try:
        build = build_artifact(output)
        evidence = evidence_directory(project_root, output / "build-manifest.json")
        value = validate_receipt(
            read_json(evidence / "publication-manifest.json"), committed_only=True
        )
        expected = {
            **ImageSelection.from_record(build).record(),
            "adapter_revision": build["adapter_revision"],
            "source_kind": build["source_kind"],
            "build_id": build["build_id"],
            "image_id": build["image_id"],
            "input_sha256": build["input_sha256"],
            "input_md5": build["input_md5"],
        }
    except (KeyError, TypeError, ValueError) as error:
        message = (
            "a verified complete publication manifest matching selected build "
            "is required"
        )
        raise DeliveryError(message) from error
    if any(value.get(key) != item for key, item in expected.items()):
        message = "Publication disagrees with selected exact build"
        raise DeliveryError(message)
    return value


@dataclass(frozen=True)
class DeliverySelection:
    """Select delivery authority and optional exact retained build evidence."""

    local: bool = False
    build_manifest: Path | None = None
