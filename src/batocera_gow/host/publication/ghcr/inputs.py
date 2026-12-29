"""Exact Docker schema 2 descriptors and retained input admission."""

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.builder.inventory.saved import STOCK_LAYER_BYTES
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publication.ghcr.files import input_directory, open_input
from batocera_gow.host.publication.policy import STOCK_BASE_REPOSITORY
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)

MANIFEST_MEDIA_TYPE = "application/vnd.docker.distribution.manifest.v2+json"
CONFIG_MEDIA_TYPE = "application/vnd.docker.container.image.v1+json"
LAYER_MEDIA_TYPE = "application/vnd.docker.image.rootfs.diff.tar.gzip"
LAYER_SPOOL_NAME = "layer.gzip"
LAYER_SPOOL_LIMIT = 10_000_000_000
METADATA_LIMIT = 16 * 1024**2

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class Blob:
    """Intrinsic SHA-256, byte length and Docker media type of an encoded blob."""

    digest: str
    size: int
    media_type: str

    def record(self) -> dict[str, Json]:
        """Return the Docker schema 2 descriptor in wire field order."""
        return {"mediaType": self.media_type, "size": self.size, "digest": self.digest}


@dataclass(frozen=True, slots=True)
class ExactBase:
    """An immutable selection and its pinned, ordered encoded layers."""

    reference: str
    image: str
    layers: tuple[Blob, ...]
    tar_names: tuple[str, ...]
    manifest_digest: str | None = None


# The retained base-verification record pins the config ID and TAR order. Ticket
# 19's exact descriptor reconciliation pins the Moby gzip digests and lengths.
STOCK_43 = ExactBase(
    reference=STOCK_BASE_REPOSITORY
    + ":batocera-v43.1-generic-build-aee4dcfff8304c5b9965489b7513b486",
    image="sha256:c06be8269a0a61a00d027e4a347581123bf11d307fae5af546b8a20e40ee6dcf",
    layers=(
        Blob(
            digest="sha256:d8abde8cf38efeb6c6f9f1915eaeef3cdff411bee6a319e7414734de9c5bea3e",
            size=6_074_506_817,
            media_type=LAYER_MEDIA_TYPE,
        ),
        Blob(
            digest="sha256:2ab4c80ac18555f2458ddac977babc2c2c65723d5f0b5dac129c4256da310cd8",
            size=3_116_606_349,
            media_type=LAYER_MEDIA_TYPE,
        ),
        Blob(
            digest="sha256:3635cc834f71f6c9bc7381279f9b555ccdc110265d2c8d08ec0606537ffbcc56",
            size=339,
            media_type=LAYER_MEDIA_TYPE,
        ),
    ),
    tar_names=("stock-000.tar", "stock-001.tar", "stock-share.tar"),
)
STOCK_44 = ExactBase(
    reference=STOCK_BASE_REPOSITORY
    + ":batocera-v44-v3-build-0a54d6bd7e0b4e84a813a4ab53de5895",
    image="sha256:b227f1bdb59e76fa24d30804089378147e92149a26db7825536cec512a8a2ccb",
    layers=(
        Blob(
            digest="sha256:9284e5e9f8b07634a73efeaf814189e7606ce6a74fb46ac0978f99e817767d1d",
            size=6_010_622_153,
            media_type=LAYER_MEDIA_TYPE,
        ),
        Blob(
            digest="sha256:da4a6d785bd0c7d9cc19aaeac47a91349436e3673837588f9636b508cafeca7a",
            size=3_356_118_653,
            media_type=LAYER_MEDIA_TYPE,
        ),
        Blob(
            digest="sha256:739453125cc0886184ebcf3813adc81a73e0b68572c1d8ef4797dda340fc6f28",
            size=340,
            media_type=LAYER_MEDIA_TYPE,
        ),
    ),
    tar_names=("stock-000.tar", "stock-001.tar", "stock-share.tar"),
    manifest_digest=(
        "sha256:ce7fe1d59464408be37d814dbe4a802a22db3a9a25259a5245cf510164a24459"
    ),
)


@dataclass(frozen=True, slots=True)
class LayerInput:
    """A retained TAR, its uncompressed DiffID and size, and its encoded blob."""

    path: Path
    diff_id: str
    blob: Blob
    size: int


@dataclass(frozen=True, slots=True)
class PreparedBase:
    """Read-only admission of the original config and deterministic manifest."""

    config: bytes
    config_blob: Blob
    layers: tuple[LayerInput, ...]
    manifest: bytes
    digest: str

    @property
    def descriptors(self) -> tuple[Blob, ...]:
        """Return the config first, then each layer in exact manifest order."""
        return (self.config_blob, *(layer.blob for layer in self.layers))


def _digest(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _retained_layers(
    root: Path,
    input_dir: Path,
    exact: ExactBase,
    physical: list[Json],
    diff_ids: list[Json],
) -> tuple[LayerInput, ...]:
    layers: list[LayerInput] = []
    with input_directory(input_dir) as directory:
        for name, raw, diff_id, blob in zip(
            exact.tar_names, physical, diff_ids, exact.layers, strict=True
        ):
            layer = record(raw)
            path = root / text(layer.get("path"))
            size = layer.get("bytes")
            diff = text(diff_id)
            if (
                Path(name).name != name
                or path != input_dir / name
                or type(size) is not int
                or not 0 < size <= STOCK_LAYER_BYTES
                or _DIGEST.fullmatch(diff) is None
                or _DIGEST.fullmatch(blob.digest) is None
                or blob.media_type != LAYER_MEDIA_TYPE
                or not 0 < blob.size <= LAYER_SPOOL_LIMIT
            ):
                message = "Retained stock layer disagrees with the ordered exact layout"
                raise ValueError(message)
            info = os.stat(name, dir_fd=directory, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                message = "Exact retained stock layer is missing or has changed size"
                raise ValueError(message)
            layers.append(LayerInput(path=path, diff_id=diff, blob=blob, size=size))
    return tuple(layers)


def admit_base(
    *, paths: ProjectPaths, producer: dict[str, Json], exact: ExactBase
) -> PreparedBase:
    """Pin original config bytes, ordered TAR inputs and compact schema 2 bytes.

    Args:
        paths: Selected independent project root.
        producer: Original stock producer already admitted by base preflight.
        exact: Selected immutable image and ordered encoded descriptor pins.

    Returns:
        Config and manifest bytes and a metadata-only layer admission. The
        caller must separately verify encoded bytes before any upload.
    """
    if producer.get("image_id") != exact.image:
        message = "Stock producer does not match the pinned image ID"
        raise ValueError(message)
    verification = paths.assert_local(text(producer.get("verification")))
    config_path = verification.with_name("image-config.json")
    with (
        input_directory(config_path.parent) as directory,
        open_input(directory, config_path.name) as stream,
    ):
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= METADATA_LIMIT:
            message = "Original stock configuration is not a bounded regular file"
            raise ValueError(message)
        config = stream.read(info.st_size + 1)
    if _digest(config) != exact.image:
        message = "Original stock configuration bytes do not match the pinned image ID"
        raise ValueError(message)
    rootfs = record(record(decode(config.decode("utf-8"))).get("rootfs"))
    diff_ids = sequence(producer.get("layers"))
    physical = sequence(producer.get("physical_layers"))
    if (
        rootfs.get("type") != "layers"
        or rootfs.get("diff_ids") != diff_ids
        or not diff_ids
        or len(diff_ids) != len(physical)
        or len(diff_ids) != len(exact.layers)
        or len(diff_ids) != len(exact.tar_names)
        or len(set(exact.tar_names)) != len(diff_ids)
        or producer.get("physical_layer_limit_bytes") != STOCK_LAYER_BYTES
    ):
        message = "Original stock configuration and retained ordered layers disagree"
        raise ValueError(message)
    layers = _retained_layers(
        root=paths.root,
        input_dir=verification.parent.parent / "layers",
        exact=exact,
        physical=physical,
        diff_ids=diff_ids,
    )
    config_blob = Blob(
        digest=exact.image, size=len(config), media_type=CONFIG_MEDIA_TYPE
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
        message = "Exact stock config and manifest exceed the private metadata limit"
        raise ValueError(message)
    manifest_digest = _digest(manifest)
    if exact.manifest_digest is not None and manifest_digest != exact.manifest_digest:
        message = "Docker schema 2 bytes do not match the pinned manifest digest"
        raise ValueError(message)
    return PreparedBase(
        config=config,
        config_blob=config_blob,
        layers=layers,
        manifest=manifest,
        digest=manifest_digest,
    )
