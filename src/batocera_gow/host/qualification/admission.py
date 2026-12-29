"""Verify explicit stock-preserving builds before any native transport activity."""

import json
import os
import re
import select
import subprocess
import time
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.provenance import BUILD_MANIFEST_SCHEMA
from batocera_gow.runtime.emulators.media.catalog import emulator_case
from batocera_gow.runtime.integration_cases import (
    INTEGRATION_MANIFEST_LABEL,
    MANIFEST_VERSION,
    MAX_MANIFEST_LABEL_LENGTH,
    CaseDefinition,
    resolve_selectors,
)
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

BUILD_GUIDANCE = (
    "Native setup requires a new explicit batocera-gow-build before retrying"
)
MAX_IMAGE_BYTES = 32 * 1024**3


def stock_inspection_scope(
    selection: ImageSelection, selectors: Sequence[str]
) -> tuple[set[str], tuple[str, ...]]:
    """Select mandatory individual files and shared stock inspection prefixes."""
    contract = StockContract(selection)
    names = {
        definition.legacy_name
        for definition in (resolve_selectors(selectors) if selectors else ())
        if definition.applicable(selection) and definition.probe == "emulator"
    }
    required = {
        "/usr/bin/hotkeygen",
        "/usr/bin/evmapy",
        contract.launcher,
        contract.launcher_source,
        "/usr/bin/udevadm",
        contract.sdl2,
        "/lib/libudev.so.1.6.3",
        "/etc/hotkeygen/default_mapping.conf",
        "/etc/hotkeygen/default_context.conf",
        "/etc/hotkeygen/common_context.conf",
        "/usr/share/evmapy/hotkeys.keys",
        "/usr/share/emulationstation/es_systems.cfg",
        *contract.input_sources,
        *(
            path
            for name in names
            for path in emulator_case(name).inventory_paths(selection)
        ),
    }
    packages = (
        ("configgen", "evmapy")
        if contract.legacy
        else (
            "batocera_launch",
            "batocera_launch_libretro",
            "batocera_common",
            "evmapy",
            "hotkeygen",
        )
    )
    prefixes = tuple(f"{contract.package_root}/{package}/" for package in packages)
    return required, prefixes


def _write_archive(stream: BinaryIO, data: bytes) -> None:
    """Bound compressed storage before each write, including the gzip trailer."""
    if stream.tell() + len(data) > MAX_IMAGE_BYTES:
        message = "Local image archive exceeds bounded native transfer storage"
        raise NativeError(message)
    stream.write(data)


def _save_archive(command: list[str], stream: BinaryIO, timeout: float) -> None:
    """Supervise a pipe producer and gzip its exact bytes within one deadline."""
    deadline = time.monotonic() + timeout
    # The gzip wrapper has no filename and a zero timestamp, unlike path-based gzip.
    compressor = zlib.compressobj(level=1, wbits=31)
    raw_bytes = 0
    with subprocess.Popen(  # noqa: S603 - frozen trusted Docker argv; no shell or destination path.
        command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as child:
        try:
            if child.stdout is None:
                message = "Local image save output unavailable"
                raise NativeError(message)
            descriptor = child.stdout.fileno()
            os.set_blocking(descriptor, False)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                if not select.select([descriptor], [], [], remaining)[0]:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    data = os.read(descriptor, 1024**2)
                except BlockingIOError:
                    continue
                if not data:
                    break
                raw_bytes += len(data)
                if raw_bytes > MAX_IMAGE_BYTES:
                    message = "Local image save exceeds bounded raw archive size"
                    raise NativeError(message)
                _write_archive(stream, compressor.compress(data))
            child.wait(timeout=max(0, deadline - time.monotonic()))
            if child.returncode:
                raise subprocess.CalledProcessError(child.returncode, command)
            _write_archive(stream, compressor.flush())
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(command, timeout)
        finally:
            # Popen.kill polls before signalling and is a no-op after a reaped exit.
            # Kill before waiting so an open pipe or an early EOF cannot hang cleanup.
            child.kill()
            child.wait()


class LocalImages(Protocol):
    """The local Docker process boundary, never an implicit image builder."""

    def inspect(self, image: str) -> dict[str, object]:
        """Return inspection of exactly the supplied immutable image."""
        ...

    def save(self, image: str, destination: Path, timeout: float) -> None:
        """Save a Docker-loadable archive with a finite deadline to owned storage."""
        ...


class DockerImages:
    """Run local Docker image operations with an injected command prefix."""

    def __init__(self, command: list[str]) -> None:
        """Borrow a trusted local Docker argv prefix without invoking a shell."""
        self.command: tuple[str, ...] = tuple(command)

    def inspect(self, image: str) -> dict[str, object]:
        """Inspect one immutable local image without pulling or changing tags."""
        try:
            completed = subprocess.run(  # noqa: S603 - trusted Docker prefix; immutable ID is a separate argv element.
                [*self.command, "image", "inspect", image],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if completed.returncode:
                raise NativeError(BUILD_GUIDANCE)
            values = sequence(json.loads(completed.stdout))
            if len(values) != 1:
                raise NativeError(BUILD_GUIDANCE)
            return record(values[0])
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise NativeError(BUILD_GUIDANCE) from error

    def save(self, image: str, destination: Path, timeout: float) -> None:
        """Gzip exact Docker-save bytes to exclusive parent-owned private storage.

        Bound raw bytes, compressed bytes and the combined save/compression time.
        The caller owns destination cleanup, including partial output on failure.
        Docker receives only a pipe, never authority to create the output path.
        """
        try:
            with os.fdopen(
                os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                "wb",
            ) as stream:
                _save_archive([*self.command, "image", "save", image], stream, timeout)
        except subprocess.CalledProcessError as error:
            message = "Local image save failed"
            raise NativeError(message) from error
        except (OSError, subprocess.TimeoutExpired) as error:
            message = "Bounded local image save failed"
            raise NativeError(message) from error


def _build_image(build: dict[str, object]) -> str:
    """Require a successful stock-preserving build with an immutable identity."""
    image = text(build.get("image_id"))
    source = text(build.get("adapter_revision"))
    kind = build.get("source_kind")
    build_id = text(build.get("build_id"))
    try:
        selection = ImageSelection.from_record(build)
    except ValueError as error:
        raise NativeError(BUILD_GUIDANCE) from error
    if (
        build.get("schema") != BUILD_MANIFEST_SCHEMA
        or build.get("status") != "success"
        or build.get("inventory_verified") is not True
        or re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None
        or re.fullmatch(r"[a-f0-9]{32}", build_id) is None
        or not (
            (kind == "git" and re.fullmatch(r"[a-f0-9]{40}", source))
            or (kind == "worktree" and source == "worktree")
        )
        or re.fullmatch(r"[a-f0-9]{64}", text(build.get("input_sha256"))) is None
        or build.get("local_image")
        != "batocera-gow-full-experiment:" + selection.immutable_tag(build_id)
    ):
        raise NativeError(BUILD_GUIDANCE)
    return image


def _verify_local_image(local: dict[str, object], build: dict[str, object]) -> None:
    """Bind selected build metadata to Docker's immutable local image identity."""
    labels = record(record(local.get("Config")).get("Labels"))
    selection = ImageSelection.from_record(build)
    expected = {
        "org.opencontainers.image.revision": build["adapter_revision"],
        "org.opencontainers.image.version": selection.release,
        "io.gow.full-x86.cpu-variant": selection.cpu_variant,
        "io.gow.full-x86.display-backend": selection.display_backend,
        "io.gow.full-x86.experimental": "true",
        "io.gow.full-x86.input.sha256": build["input_sha256"],
        "io.gow.full-x86.source.kind": build["source_kind"],
        "io.gow.full-x86.build-id": build["build_id"],
    }
    if local.get("Id") != build["image_id"] or any(
        labels.get(key) != value for key, value in expected.items()
    ):
        raise NativeError(BUILD_GUIDANCE)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        message = "Duplicate integration manifest label fields"
        raise ValueError(message)
    return fields


def admit_packaged_manifest(
    labels: Mapping[str, object], cases: Iterable[CaseDefinition]
) -> None:
    """Require the same manifest and each selected applicable revision.

    The caller supplies labels from the exact inspected local image. This is
    an early version check, not a substitute for the installed declaration.
    """
    label = labels.get(INTEGRATION_MANIFEST_LABEL)
    message = (
        "Packaged integration manifest label is missing or malformed; rebuild the image"
    )
    if not isinstance(label, str) or len(label) > MAX_MANIFEST_LABEL_LENGTH:
        raise NativeError(message)
    try:
        manifest: object = json.loads(label, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as error:
        raise NativeError(message) from error
    if not isinstance(manifest, dict) or not isinstance(manifest.get("cases"), dict):
        raise NativeError(message)
    version = manifest.get("version")
    if type(version) is not int or version != MANIFEST_VERSION:
        message = f"Packaged integration manifest version must be {MANIFEST_VERSION}"
        raise NativeError(message)
    revisions = manifest["cases"]
    for case in cases:
        revision = revisions.get(case.id)
        if type(revision) is not int or revision != case.contract_version:
            message = (
                f"Packaged integration case {case.id} must have "
                f"contract revision {case.contract_version}"
            )
            raise NativeError(message)


@dataclass(frozen=True)
class BuildSnapshot:
    """A selected stock-verified immutable image, independent of later edits."""

    root: Path
    runtime: Path
    image: str
    build_id: str

    @classmethod
    def verify(
        cls,
        root: Path,
        manifest: Path,
        runtime: Path,
        images: LocalImages,
    ) -> "BuildSnapshot":
        """Validate the selected build record and its existing immutable image."""
        try:
            build = record(json.loads(manifest.read_text(encoding="utf-8")))
            image = _build_image(build)
            _verify_local_image(images.inspect(image), build)
        except (NativeError, OSError, ValueError, TypeError, KeyError) as error:
            raise NativeError(BUILD_GUIDANCE) from error
        return cls(root, runtime, image, text(build["build_id"]))
