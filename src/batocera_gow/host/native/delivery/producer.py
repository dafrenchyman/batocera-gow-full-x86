"""Admit durable producer metadata before opening a native image archive."""

import stat

from batocera_gow.host.native.delivery.archive import (
    IMAGE_BYTE_CEILING,
    MAX_IMAGE_LAYERS,
    MAX_PATH_BYTES,
    MAX_PATH_PARTS,
    METADATA_LIMIT,
    MIN_IMAGE_INODES,
    NAME_MEMORY_BYTES,
    PARSER_MEMORY_BYTES,
    TRACKED_NAME_POSITIONS,
    ImageArchiveError,
    canonical_archive_name,
    project_stock_paths,
)


def _metadata_record(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Missing or invalid producer archive metadata"
        raise ImageArchiveError(message)
    return value


def _metadata_integer(value: object, *, maximum: int) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        message = "Invalid producer archive metadata integer"
        raise ImageArchiveError(message)
    return value


def admit_producer_metadata(
    *, build: dict[str, object], stock: dict[str, object], expected_layers: list[str]
) -> dict[str, int]:
    """Admit durable producer name budgets without opening image archives.

    Args:
        build: Selected build with image-bound preservation archive metadata.
        stock: Its compact verified stock inventory.
        expected_layers: Actual inspected image's complete ordered DiffIDs.

    Returns:
        Conservative retained-name, object and physical-archive projections.

    Raises:
        ImageArchiveError: If evidence is missing, legacy, mismatched or exceeds
            the existing parser bounds. Resident reuse need not call this gate.
    """
    base = _metadata_record(build.get("base"))
    prefix = base.get("layers")
    result = _metadata_record(_metadata_record(build.get("preservation")).get("result"))
    metadata = _metadata_record(result.get("archive_metadata"))
    if (
        not isinstance(prefix, list)
        or not prefix
        or len(expected_layers) > MAX_IMAGE_LAYERS
        or expected_layers[: len(prefix)] != prefix
        or result.get("layers") != expected_layers
        or type(metadata.get("schema")) is not int
        or metadata.get("schema") != 1
        or metadata.get("path_grammar") != "canonical-posix-4096-128-v1"
        or not isinstance(build.get("image_id"), str)
        or not isinstance(build.get("build_id"), str)
        or metadata.get("image") != build["image_id"]
        or metadata.get("build_id") != build["build_id"]
        or metadata.get("diff_ids") != expected_layers[len(prefix) :]
    ):
        message = "Producer archive metadata does not bind selected image layers"
        raise ImageArchiveError(message)
    added = metadata.get("layers")
    physical = base.get("physical_layers")
    if (
        not isinstance(added, list)
        or len(added) != len(expected_layers) - len(prefix)
        or not isinstance(physical, list)
        or len(physical) != len(prefix)
    ):
        message = "Producer archive metadata has incomplete physical layers"
        raise ImageArchiveError(message)
    entries = _metadata_record(stock.get("entries"))
    stock_headers: list[tuple[str, bool]] = []
    for raw_name, raw_entry in entries.items():
        entry = _metadata_record(raw_entry)
        kind = _metadata_integer(entry.get("type"), maximum=stat.S_IFMT(0xFFFF))
        name = raw_name.removeprefix("/").removesuffix("/") or "."
        directory = stat.S_ISDIR(kind)
        stock_headers.append(
            (canonical_archive_name(name, directory=directory), directory)
        )
    name_bytes, positions, objects = project_stock_paths(
        stock_headers, layer_count=len(prefix)
    )
    archive_bytes = sum(
        _metadata_integer(
            _metadata_record(layer).get("bytes"), maximum=IMAGE_BYTE_CEILING
        )
        for layer in physical
    )
    for raw_layer in added:
        layer = _metadata_record(raw_layer)
        retained_positions = _metadata_integer(
            layer.get("retained_positions"), maximum=TRACKED_NAME_POSITIONS
        )
        retained_bytes = _metadata_integer(
            layer.get("retained_name_bytes"), maximum=NAME_MEMORY_BYTES
        )
        charged = _metadata_integer(
            layer.get("charged_objects"), maximum=MIN_IMAGE_INODES
        )
        path_bytes = _metadata_integer(
            layer.get("max_path_bytes"), maximum=MAX_PATH_BYTES
        )
        parts = _metadata_integer(layer.get("max_path_parts"), maximum=MAX_PATH_PARTS)
        if (
            charged < retained_positions
            or bool(retained_positions) != bool(retained_bytes)
            or bool(retained_positions) != bool(path_bytes)
            or bool(retained_positions) != bool(parts)
        ):
            message = "Inconsistent producer archive metadata counts"
            raise ImageArchiveError(message)
        name_bytes += 2 * retained_bytes
        positions += 2 * retained_positions
        objects += charged
        archive_bytes += _metadata_integer(
            layer.get("archive_bytes"), maximum=IMAGE_BYTE_CEILING
        )
    # Global paths are a subset of the union of layer-local paths. Charging
    # additions twice is conservative without retaining or trusting their names.
    outer_name_bytes = 65536
    outer_positions = 1024
    if (
        name_bytes + outer_name_bytes > NAME_MEMORY_BYTES
        or positions + outer_positions > TRACKED_NAME_POSITIONS
        or objects > MIN_IMAGE_INODES
    ):
        message = "Producer archive metadata exceeds parser admission allowance"
        raise ImageArchiveError(message)
    return {
        "retained_name_bytes": name_bytes + outer_name_bytes,
        "retained_positions": positions + outer_positions,
        "charged_objects": objects,
        "parser_memory_bytes": PARSER_MEMORY_BYTES,
        "archive_bytes_upper": (
            archive_bytes + METADATA_LIMIT * (len(expected_layers) + 2)
        ),
    }
