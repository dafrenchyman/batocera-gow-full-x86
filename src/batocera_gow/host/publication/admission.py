"""Effect-free admission of the exact selected application and source route."""

import hashlib
import re
from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output.records import evidence_directory
from batocera_gow.host.publication.commands import CommandRunner, DeliveryError
from batocera_gow.host.publication.policy import provenance
from batocera_gow.host.publication.records import read_json
from batocera_gow.host.publication.source import base_preflight, source_preflight
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA
from batocera_gow.runtime.selection import ImageSelection


def _build_identity(manifest: dict[str, Json], *, working_tree: bool) -> str:
    """Validate the selected build record without consulting the current checkout."""
    try:
        provenance(manifest)
        selection = ImageSelection.from_record(manifest)
    except (TypeError, ValueError) as error:
        message = "build identity unavailable or inconsistent"
        raise DeliveryError(message) from error
    if manifest.get("schema") != BUILD_MANIFEST_SCHEMA or manifest.get(
        "source_kind"
    ) != ("worktree" if working_tree else "git"):
        message = "build source mode does not match the selected publication mode"
        raise DeliveryError(message)
    expected = "batocera-gow-full-experiment:" + selection.immutable_tag(
        text(manifest["build_id"])
    )
    if manifest.get("local_image") != expected:
        message = "build image does not match its immutable build tag"
        raise DeliveryError(message)
    return expected


def validate_build(
    paths: ProjectPaths,
    output: Path,
    runner: CommandRunner,
    *,
    working_tree: bool = False,
    configuration: bytes | None = None,
) -> dict[str, Json]:
    """Require verified stock evidence and the exact immutable local built image.

    Args:
        paths: Checkout containing the selected owned build evidence.
        output: Owned build-artifact directory.
        runner: Borrowed Docker command boundary.
        working_tree: Require a worktree build rather than a committed build.
        configuration: Optional retained exact config for file-only preflight.
            This validates saved identity, not current daemon availability.

    Returns:
        The verified build manifest, without changing its source identity.

    Raises:
        DeliveryError: Build evidence or the local image does not match.
    """
    for name in (
        "build-manifest.json",
        "stock-manifest.json",
        "publication-manifest.json",
    ):
        paths.assert_local(output / name)
    manifest = read_json(output / "build-manifest.json")
    if manifest.get("role", "application") != "application":
        message = "Selected build does not have the application role"
        raise DeliveryError(message)
    if (
        manifest.get("status") != "success"
        or manifest.get("inventory_verified") is not True
    ):
        message = (
            "build and stock inventory verification must succeed before publication"
        )
        raise DeliveryError(message)
    evidence = evidence_directory(paths.root, output / "build-manifest.json")
    if not (evidence / "stock-manifest.json").is_file():
        message = "stock-manifest.json is missing"
        raise DeliveryError(message)
    try:
        selection = ImageSelection.from_record(manifest)
    except ValueError as error:
        message = "unexpected Batocera release/variant/display selection"
        raise DeliveryError(message) from error
    expected = _build_identity(manifest, working_tree=working_tree)
    image_id = (
        "sha256:" + hashlib.sha256(configuration).hexdigest()
        if configuration is not None
        else runner(
            ["docker", "image", "inspect", "--format", "{{.Id}}", expected]
        ).stdout.strip()
    )
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) or image_id != manifest.get(
        "image_id"
    ):
        message = "local image does not match build manifest"
        raise DeliveryError(message)
    try:
        labels = (
            record(
                record(record(decode(configuration.decode("utf-8"))).get("config")).get(
                    "Labels"
                )
            )
            if configuration is not None
            else record(
                decode(
                    runner(
                        [
                            "docker",
                            "image",
                            "inspect",
                            "--format",
                            "{{json .Config.Labels}}",
                            expected,
                        ]
                    ).stdout
                )
            )
        )
    except (ValueError, TypeError) as error:
        message = "local image selection metadata unavailable"
        raise DeliveryError(message) from error
    if (
        labels.get("org.opencontainers.image.version") != selection.release
        or labels.get("io.gow.full-x86.cpu-variant") != selection.cpu_variant
        or labels.get("io.gow.full-x86.display-backend") != selection.display_backend
    ):
        message = "local image selection metadata disagrees with build"
        raise DeliveryError(message)
    expected_labels = {
        "org.opencontainers.image.revision": manifest["adapter_revision"],
        "io.gow.full-x86.source.kind": manifest["source_kind"],
        "io.gow.full-x86.input.sha256": manifest["input_sha256"],
        "io.gow.full-x86.input.md5": manifest["input_md5"],
        "io.gow.full-x86.build-id": manifest["build_id"],
        "io.gow.full-x86.experimental": "true",
    }
    if any(labels.get(key) != value for key, value in expected_labels.items()):
        message = "local image source/input provenance disagrees with build"
        raise DeliveryError(message)
    return manifest


def application_preflight(
    *,
    paths: ProjectPaths,
    output: Path,
    runner: CommandRunner,
    working_tree: bool = False,
    configuration: bytes | None = None,
) -> dict[str, Json]:
    """Validate the local application and intended strict consumer without pulls."""
    manifest = validate_build(
        paths=paths,
        output=output,
        runner=runner,
        working_tree=working_tree,
        configuration=configuration,
    )
    stock = read_json(
        evidence_directory(paths.root, output / "build-manifest.json")
        / "stock-manifest.json"
    )
    source = source_preflight(
        paths=paths,
        producer=manifest,
        stock=stock,
        dependency_recipe=(
            evidence_directory(paths.root, output / "build-manifest.json")
            / "runtime/.build-inputs/build-assets/bridge.nix"
            if "composition" in manifest
            else None
        ),
    )
    if "composition" in manifest:
        preservation = record(manifest.get("preservation"))
        evidence = evidence_directory(paths.root, output / "build-manifest.json")
        report = paths.assert_local(evidence / text(preservation.get("report")))
        if not report.is_relative_to(evidence):
            message = "Application preservation report escapes selected evidence"
            raise DeliveryError(message)
        saved_bytes = (
            configuration
            if configuration is not None
            else report.with_name("image-config.json").read_bytes()
        )
        saved = record(decode(saved_bytes.decode("utf-8")))
        composition = record(manifest["composition"])
        layers = sequence(composition.get("layers"))
        base = record(manifest.get("base"))
        base_plan = base_preflight(
            paths=paths,
            selected=paths.assert_local(text(base.get("verification"))).parent.parent
            / "base-verification.json",
        )
        preserved = read_json(report)
        if (
            record(saved.get("rootfs")).get("diff_ids") != layers
            or layers[: len(sequence(base.get("layers")))] != base.get("layers")
            or base_plan["producer"] != base
            or preserved.get("image") != manifest["image_id"]
            or preserved.get("layers") != layers
            or "sha256:" + hashlib.sha256(saved_bytes).hexdigest()
            != manifest["image_id"]
            or preservation.get("image") != manifest["image_id"]
            or preservation.get("build_id") != manifest["build_id"]
            or preservation.get("result") != preserved
            or preserved.get("protected_content_preserved") is not True
            or preserved.get("configuration_verified") is not True
            or preserved.get("base_image") != base.get("image_id")
        ):
            message = "Saved application composition/base/preservation disagrees"
            raise DeliveryError(message)
    return {
        "role": "application",
        "producer": manifest,
        "source": source,
        "consumer_route": "committed-published-preparation"
        if manifest["source_kind"] == "git"
        else "worktree-published-preparation-refused",
        "registry": "not-contacted",
        "local_observation": "saved-configuration-only"
        if configuration is not None
        else "resident-image",
    }
