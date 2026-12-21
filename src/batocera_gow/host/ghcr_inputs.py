"""Exact Docker schema 2 inputs and the one private GHCR layer spool."""

import hashlib
import json
import os
import re
import stat
import subprocess
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from batocera_gow.builder.inventory import STOCK_LAYER_BYTES
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.native_remote import (
    NativeError,
    admit_storage,
    identity,
    open_directory,
    storage_observation,
)
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.publication import STOCK_BASE_REPOSITORY

MANIFEST_MEDIA_TYPE = "application/vnd.docker.distribution.manifest.v2+json"
CONFIG_MEDIA_TYPE = "application/vnd.docker.container.image.v1+json"
LAYER_MEDIA_TYPE = "application/vnd.docker.image.rootfs.diff.tar.gzip"
LAYER_SPOOL_NAME = "layer.gzip"
LAYER_SPOOL_LIMIT = 10_000_000_000
METADATA_LIMIT = 16 * 1024**2
PRIVATE_FILE_MODE = 0o600
PRIVATE_DIRECTORY_MODE = 0o700

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_ENCODED_CHUNK = 64 * 1024
_DECODED_CHUNK = 1024**2
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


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


@contextmanager
def _directory(path: Path) -> Iterator[int]:
    try:
        descriptor = open_directory(path)
    except NativeError as error:
        message = "GHCR inputs require canonical absolute directories"
        raise ValueError(message) from error
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def _open_read(directory: int, name: str) -> BinaryIO:
    return os.fdopen(os.open(name, _READ_FLAGS, dir_fd=directory), "rb")


def _retained_layers(
    root: Path,
    input_dir: Path,
    exact: ExactBase,
    physical: list[Json],
    diff_ids: list[Json],
) -> tuple[LayerInput, ...]:
    layers: list[LayerInput] = []
    with _directory(input_dir) as directory:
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
        _directory(config_path.parent) as directory,
        _open_read(directory, config_path.name) as stream,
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


@contextmanager
def _scratch(path: Path) -> Iterator[int]:
    with _directory(path) as directory:
        info = os.fstat(directory)
        if (
            info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
        ):
            message = "GHCR scratch must be an owned mode-0700 directory"
            raise ValueError(message)
        yield directory


def _admit_capacity(directory: Path, size: int) -> None:
    if type(size) is not int or not 0 <= size <= LAYER_SPOOL_LIMIT:
        message = "Requested layer spool exceeds the private spool limit"
        raise ValueError(message)
    try:
        admit_storage(
            {"scratch": storage_observation(directory)},
            {
                "ghcr-spool": {
                    "scratch": {
                        "bytes": size + METADATA_LIMIT,
                        # Spool, checkpoint and the temporary atomic update.
                        "inodes": 3,
                        "allocation_units": 3,
                    }
                }
            },
        )
    except NativeError as error:
        message = f"GHCR scratch admission refused: {error}"
        raise ValueError(message) from error


def admit_capacity(directory: Path, size: int) -> None:
    """Require known writer capacity for new encoded bytes and private metadata.

    The directory must already be privately owned. Pass zero when reusing a
    retained spool, whose allocation is already reflected in available bytes.
    The native admission also checks inodes, quota and effective tmpfs memory.
    """
    with _scratch(directory):
        _admit_capacity(directory, size)


def _snapshot(info: os.stat_result) -> tuple[object, ...]:
    return (
        identity(info),
        info.st_mode,
        info.st_size,
        info.st_nlink,
        info.st_ctime_ns,
        info.st_mtime_ns,
    )


def _owned_file(info: os.stat_result) -> bool:
    return (
        stat.S_ISREG(info.st_mode)
        and info.st_uid == os.geteuid()
        and stat.S_IMODE(info.st_mode) == PRIVATE_FILE_MODE
        and info.st_nlink == 1
    )


def _same_spool(directory: int, info: os.stat_result) -> None:
    on_disk = os.stat(LAYER_SPOOL_NAME, dir_fd=directory, follow_symlinks=False)
    if not _owned_file(info) or _snapshot(on_disk) != _snapshot(info):
        message = "GHCR layer spool is not the same private owned file"
        raise ValueError(message)


def _verify_bytes(
    stream: BinaryIO, layer: LayerInput, check: Callable[[], None]
) -> None:
    encoded = hashlib.sha256()
    decoded = hashlib.sha256()
    decoder = zlib.decompressobj(wbits=31)
    remaining = layer.blob.size
    decoded_size = 0
    try:
        while remaining:
            check()
            chunk = stream.read(min(_ENCODED_CHUNK, remaining))
            if not chunk:
                message = "Exact GHCR spool ended before its pinned length"
                raise ValueError(message)
            remaining -= len(chunk)
            encoded.update(chunk)
            while chunk:
                check()
                plain = decoder.decompress(chunk, _DECODED_CHUNK)
                decoded_size += len(plain)
                if decoded_size > layer.size or decoder.unused_data:
                    message = "GHCR gzip spool exceeds its TAR or has trailing data"
                    raise ValueError(message)
                decoded.update(plain)
                chunk = decoder.unconsumed_tail
    except zlib.error as error:
        message = "GHCR layer spool is not a valid gzip stream"
        raise ValueError(message) from error
    if (
        not decoder.eof
        or decoded_size != layer.size
        or "sha256:" + encoded.hexdigest() != layer.blob.digest
        or "sha256:" + decoded.hexdigest() != layer.diff_id
    ):
        message = "GHCR gzip spool does not match its exact descriptor and retained TAR"
        raise ValueError(message)


def _verified_spool(
    directory: int, layer: LayerInput, check: Callable[[], None]
) -> BinaryIO:
    check()
    stream = _open_read(directory, LAYER_SPOOL_NAME)
    verified = False
    try:
        before = os.fstat(stream.fileno())
        _same_spool(directory, before)
        if not 0 < before.st_size == layer.blob.size <= LAYER_SPOOL_LIMIT:
            message = "GHCR layer spool length disagrees with its exact encoded size"
            raise ValueError(message)
        _verify_bytes(stream=stream, layer=layer, check=check)
        check()
        _same_spool(directory, before)
        stream.seek(0)
        verified = True
    finally:
        if not verified:
            stream.close()
    return stream


def verify_layer(
    *, directory: Path, layer: LayerInput, check: Callable[[], None]
) -> BinaryIO:
    """Verify a retained spool for restart; return an owned, rewound read handle.

    No file is created or replaced. The caller should close the returned handle
    and must keep exclusive ownership of scratch through its use.
    """
    with _scratch(directory) as descriptor:
        return _verified_spool(directory=descriptor, layer=layer, check=check)


class SpoolUnsettledError(ValueError):
    """The layer encoder may still hold and write its private output."""


def _encode(  # noqa: PLR0913 - pin the process executable, streams, limit, clock and lock.
    *,
    encoder: Path,
    source: BinaryIO,
    output: BinaryIO,
    limit: int,
    check: Callable[[], None],
    lock_fd: int | None,
) -> None:
    with _directory(encoder.parent) as directory:
        fd = os.open(encoder.name, _READ_FLAGS, dir_fd=directory)
    try:
        executable = os.fstat(fd)
        if (
            not stat.S_ISREG(executable.st_mode)
            or executable.st_uid not in {0, os.geteuid()}
            or executable.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        ):
            message = "GHCR gzip encoder must be an approved owned executable"
            raise ValueError(message)
        check()
        child = subprocess.Popen(  # noqa: S603 - explicit approved executable; no shell.
            [f"/proc/self/fd/{fd}", str(limit)],
            stdin=source,
            stdout=output,
            stderr=subprocess.DEVNULL,
            env={},
            pass_fds=(fd,) if lock_fd is None else (fd, lock_fd),
        )
    finally:
        os.close(fd)
    try:
        while True:
            check()
            try:
                status = child.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                continue
            break
    finally:
        if child.poll() is None:
            child.kill()
            try:
                child.wait(timeout=1)
            except subprocess.TimeoutExpired as error:
                message = "GHCR gzip encoder settlement is unknown; retain the spool"
                raise SpoolUnsettledError(message) from error
    if status != 0:
        message = "Exact layer encoding failed; use the approved Go 1.24.10 producer"
        raise ValueError(message)


def _create_spool(
    *,
    directory: int,
    layer: LayerInput,
    encoder: Path,
    check: Callable[[], None],
    lock_fd: int | None,
) -> None:
    with (
        _directory(layer.path.parent) as retained_dir,
        _open_read(retained_dir, layer.path.name) as source,
    ):
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size != layer.size:
            message = "Exact retained stock layer changed before encoding"
            raise ValueError(message)
        check()
        fd = os.open(
            LAYER_SPOOL_NAME,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            mode=PRIVATE_FILE_MODE,
            dir_fd=directory,
        )
        with os.fdopen(fd, "wb") as output:
            os.fchmod(fd, PRIVATE_FILE_MODE)
            _same_spool(directory, os.fstat(fd))
            _encode(
                encoder=encoder,
                source=source,
                output=output,
                limit=layer.blob.size,
                check=check,
                lock_fd=lock_fd,
            )
            original = _snapshot(before)
            current = os.stat(
                layer.path.name, dir_fd=retained_dir, follow_symlinks=False
            )
            if original != _snapshot(
                os.fstat(source.fileno())
            ) or original != _snapshot(current):
                message = "Exact retained stock layer changed during encoding"
                raise ValueError(message)
            check()
            os.fsync(fd)
        check()
        os.fsync(directory)


def prepare_layer(
    *,
    directory: Path,
    layer: LayerInput,
    encoder: Path | None,
    check: Callable[[], None],
    lock_fd: int | None = None,
) -> BinaryIO:
    """Verify the fixed spool or create it once with the approved offline encoder.

    An existing spool must verify as-is. Missing encoder, failed encoding, or
    changed bytes refuse rather than replacing a spool or choosing other bytes.
    The returned owned handle is read-only and positioned at byte zero.
    The caller's lock survives in the encoder if the publishing process dies.
    """
    check()
    with _scratch(directory) as descriptor:
        try:
            os.stat(LAYER_SPOOL_NAME, dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            if encoder is None:
                message = "Missing exact layer spool and approved offline gzip encoder"
                raise ValueError(message) from None
            _admit_capacity(directory, layer.blob.size)
            _create_spool(
                directory=descriptor,
                layer=layer,
                encoder=encoder,
                check=check,
                lock_fd=lock_fd,
            )
        else:
            _admit_capacity(directory, 0)
        return _verified_spool(directory=descriptor, layer=layer, check=check)


def retire_layer(directory: Path, stream: BinaryIO) -> None:
    """Unlink the exact still-open spool after the caller proves it is unused."""
    with _scratch(directory) as descriptor:
        _same_spool(descriptor, os.fstat(stream.fileno()))
        os.unlink(LAYER_SPOOL_NAME, dir_fd=descriptor)
        os.fsync(descriptor)
