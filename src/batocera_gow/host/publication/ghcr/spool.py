"""One private encoded layer and the complete encoder child lifetime."""

import hashlib
import os
import stat
import subprocess
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from batocera_gow.common.files import identity
from batocera_gow.common.records import NativeError
from batocera_gow.common.storage import admit_storage, storage_observation
from batocera_gow.host.publication.ghcr.files import (
    PRIVATE_FILE_MODE,
    input_directory,
    open_input,
    scratch_directory,
)
from batocera_gow.host.publication.ghcr.inputs import (
    LAYER_SPOOL_LIMIT,
    LAYER_SPOOL_NAME,
    METADATA_LIMIT,
    LayerInput,
)

_ENCODED_CHUNK = 64 * 1024
_DECODED_CHUNK = 1024**2
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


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
    with scratch_directory(directory):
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
    stream = open_input(directory, LAYER_SPOOL_NAME)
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
    with scratch_directory(directory) as descriptor:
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
    with input_directory(encoder.parent) as directory:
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
        input_directory(layer.path.parent) as retained_dir,
        open_input(retained_dir, layer.path.name) as source,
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
    with scratch_directory(directory) as descriptor:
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
    with scratch_directory(directory) as descriptor:
        _same_spool(descriptor, os.fstat(stream.fileno()))
        os.unlink(LAYER_SPOOL_NAME, dir_fd=descriptor)
        os.fsync(descriptor)
