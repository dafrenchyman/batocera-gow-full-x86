"""Exact selected evidence and durable publication receipt destinations."""

from pathlib import Path

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.output.records import atomic_record, evidence_directory
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.remote_payload.json_data import Json, decode, record


def read_json(path: Path) -> dict[str, Json]:
    """Read a required object artifact, reporting only its nonsecret filename."""
    try:
        return record(decode(path.read_text(encoding="utf-8")))
    except (OSError, TypeError, ValueError) as error:
        message = f"missing or invalid artifact: {path.name}"
        raise DeliveryError(message) from error


def selected_output(paths: ProjectPaths, build_manifest: Path | None) -> Path:
    """Resolve exact retained evidence without rebuilding or canonical fallback."""
    if build_manifest is None:
        return paths.root / "output/gow-full-x86"
    build_manifest = paths.assert_local(build_manifest)
    selected = read_json(build_manifest)
    output = evidence_directory(paths.root, build_manifest)
    paths.assert_local(output)
    if not output.is_relative_to(paths.root / "output/gow-full-x86"):
        message = "selected evidence is outside owned build output"
        raise DeliveryError(message)
    retained = read_json(output / "build-manifest.json")
    for key in (
        "status",
        "inventory_verified",
        "image_id",
        "local_image",
        "adapter_revision",
        "source_kind",
        "build_id",
        "release",
        "cpu_variant",
        "display_backend",
        "input_sha256",
        "input_md5",
    ):
        if selected.get(key) != retained.get(key):
            message = "selected retained build disagrees with its evidence"
            raise DeliveryError(message)
    return output


def atomic_json(paths: ProjectPaths, path: Path, value: Json) -> None:
    """Commit owner-only JSON with file/directory durability in an owned destination."""
    paths.assert_local(path)
    atomic_record(path, value)


def receipt_destinations(paths: ProjectPaths, output: Path) -> list[Path]:
    """Select exact retained evidence, not another release's canonical receipt."""
    manifest = read_json(output / "build-manifest.json")
    retained = evidence_directory(paths.root, output / "build-manifest.json")
    destinations = [retained / "publication-manifest.json"]
    retained_receipt = destinations[0]
    if retained_receipt.is_file():
        previous_image = read_json(retained_receipt).get("image_id")
        if isinstance(previous_image, str) and previous_image != manifest.get(
            "image_id"
        ):
            message = "selected publication evidence belongs to a different image"
            raise DeliveryError(message)
    canonical = paths.root / "output/gow-full-x86"
    canonical_build = canonical / "build-manifest.json"
    if canonical_build.is_file() and read_json(canonical_build).get(
        "image_id"
    ) == manifest.get("image_id"):
        destination = canonical / "publication-manifest.json"
        previous_image = (
            read_json(destination).get("image_id") if destination.is_file() else None
        )
        if destination not in destinations and previous_image in (
            None,
            manifest.get("image_id"),
        ):
            destinations.append(destination)
    for destination in destinations:
        paths.assert_local(destination)
    return destinations


def save_receipt(
    paths: ProjectPaths, destinations: list[Path], receipt: dict[str, Json]
) -> None:
    """Never leave success in one selected destination if another write fails."""
    try:
        for destination in destinations:
            atomic_json(paths=paths, path=destination, value=receipt)
    except OSError as error:
        cleanup_error: OSError | None = None
        for destination in destinations:
            try:
                destination.unlink(missing_ok=True)
            except OSError as failure:
                cleanup_error = failure
        if cleanup_error is not None:
            raise cleanup_error from error
        raise
