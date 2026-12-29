"""Prepare exact application descriptors from retained config and ordered archives."""

import hashlib
import json
import os
import re
import stat
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.ghcr.files import input_directory, open_input
from batocera_gow.host.publication.ghcr.inputs import (
    CONFIG_MEDIA_TYPE,
    LAYER_MEDIA_TYPE,
    LAYER_SPOOL_LIMIT,
    MANIFEST_MEDIA_TYPE,
    METADATA_LIMIT,
    Blob,
    LayerInput,
    PreparedBase,
)
from batocera_gow.host.publication.ghcr.protocol import ResumeError
from batocera_gow.host.publication.ghcr.spool import admit_capacity
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)

_BLOCK = 1024**2
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def _inputs(
    paths: ProjectPaths, build: dict[str, Json]
) -> tuple[bytes, tuple[tuple[Path, str], ...]]:
    if not isinstance(build.get("composition"), dict):
        message = "Chunked publication requires a composed build with retained archives"
        raise ResumeError(message)
    composition = record(build["composition"])
    archives = sequence(composition.get("archives"))
    diff_ids = sequence(composition.get("layers"))
    evidence = paths.assert_local(text(build["evidence_root"]))
    report = paths.assert_local(
        evidence / text(record(build["preservation"])["report"])
    )
    if (
        not report.is_relative_to(evidence)
        or not diff_ids
        or len(archives) != len(diff_ids)
    ):
        message = "Retained application config or ordered archives are missing"
        raise ResumeError(message)
    with (
        input_directory(report.parent) as directory,
        open_input(directory, "image-config.json") as stream,
    ):
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= METADATA_LIMIT:
            message = "Retained application configuration is not a bounded regular file"
            raise ResumeError(message)
        config = stream.read(METADATA_LIMIT + 1)
    rootfs = record(record(decode(config.decode("utf-8")))["rootfs"])
    if (
        len(config) > METADATA_LIMIT
        or "sha256:" + hashlib.sha256(config).hexdigest() != build["image_id"]
        or rootfs.get("type") != "layers"
        or rootfs.get("diff_ids") != diff_ids
    ):
        message = "Retained application config disagrees with image or layer order"
        raise ResumeError(message)
    layers = tuple(
        (paths.assert_local(text(archive)), text(diff_id))
        for archive, diff_id in zip(archives, diff_ids, strict=True)
    )
    if any(
        not path.is_relative_to(paths.root / "output/gow-full-x86")
        or not _DIGEST.fullmatch(diff_id)
        for path, diff_id in layers
    ):
        message = "Application archives must be exact layers in owned build output"
        raise ResumeError(message)
    if any(not path.is_file() for path, _ in layers):
        message = "Chunked publication requires every retained layer archive"
        raise ResumeError(message)
    return config, layers


def check_application(paths: ProjectPaths, build: dict[str, Json]) -> None:
    """Check availability and order without reading or encoding layer bodies."""
    _inputs(paths, build)


def _encode(
    *, source: BinaryIO, destination: Path, expected: str, check: Callable[[], None]
) -> LayerInput:
    info = os.fstat(source.fileno())
    # Plenty of room for gzip framing and incompressible deflate blocks.
    bound = info.st_size + info.st_size // 100 + _BLOCK
    if not stat.S_ISREG(info.st_mode) or info.st_size <= 0 or bound > LAYER_SPOOL_LIMIT:
        message = "Application layer archive is not a bounded regular file"
        raise ResumeError(message)
    admit_capacity(destination.parent, bound)
    plain = hashlib.sha256()
    encoded = hashlib.sha256()
    gzip = zlib.compressobj(level=1, wbits=31)
    remaining = info.st_size
    with destination.open("xb") as spool:
        while remaining:
            check()
            block = source.read(min(_BLOCK, remaining))
            if not block:
                message = "Application layer archive ended before its expected size"
                raise ResumeError(message)
            remaining -= len(block)
            plain.update(block)
            compressed = gzip.compress(block)
            encoded.update(compressed)
            spool.write(compressed)
        tail = gzip.flush()
        encoded.update(tail)
        spool.write(tail)
        size = spool.tell()
    if source.read(1) or "sha256:" + plain.hexdigest() != expected or size > bound:
        message = "Application layer archive disagrees with its ordered image DiffID"
        raise ResumeError(message)
    return LayerInput(
        path=destination,
        diff_id=expected,
        blob=Blob(
            digest="sha256:" + encoded.hexdigest(),
            size=size,
            media_type=LAYER_MEDIA_TYPE,
        ),
        size=info.st_size,
    )


def prepare_application(
    *,
    paths: ProjectPaths,
    build: dict[str, Json],
    spool: Path,
    check: Callable[[], None],
) -> PreparedBase:
    """Encode the selected archives and bind each DiffID before registry writes."""
    config, archives = _inputs(paths, build)
    layers: list[LayerInput] = []
    for index, (path, diff_id) in enumerate(archives):
        with (
            input_directory(path.parent) as directory,
            open_input(directory, path.name) as source,
        ):
            layers.append(
                _encode(
                    source=source,
                    destination=spool / f"{index}.gzip",
                    expected=diff_id,
                    check=check,
                )
            )
    config_blob = Blob(
        digest=text(build["image_id"]), size=len(config), media_type=CONFIG_MEDIA_TYPE
    )
    manifest = json.dumps(
        {
            "schemaVersion": 2,
            "mediaType": MANIFEST_MEDIA_TYPE,
            "config": config_blob.record(),
            "layers": [layer.blob.record() for layer in layers],
        },
        separators=(",", ":"),
    ).encode("utf-8")
    if len(config) + len(manifest) > METADATA_LIMIT:
        message = "Application configuration and manifest exceed the metadata bound"
        raise ResumeError(message)
    return PreparedBase(
        config=config,
        config_blob=config_blob,
        layers=tuple(layers),
        manifest=manifest,
        digest="sha256:" + hashlib.sha256(manifest).hexdigest(),
    )
