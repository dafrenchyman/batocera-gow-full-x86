"""Bounded exact-image interface inspection without building or full delivery."""

import io
import json
import os
import re
import tarfile
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.development_dependencies import dependency_interface
from batocera_gow.host.native_remote import open_directory, write_at
from batocera_gow.host.native_request import Exchange, RequestError, exchange
from batocera_gow.host.runtime_inputs import (
    MAX_INPUT_BYTES,
    MAX_STAGE_FILES,
    is_native_parent_compiled_input,
    required_compiled_artifacts,
    required_compiled_inputs,
)
from batocera_gow.runtime.selection import ImageSelection


class ImageCompatibilityError(ValueError):
    """Private exact failed Docker operation with bounded original output."""

    def __init__(self, arguments: Sequence[str], result: Exchange) -> None:
        """Preserve the exact bounded operation and independently drained output."""
        super().__init__("Selected image compatibility input unavailable")
        self.facts: dict[str, object] = {
            "arguments": list(arguments),
            "returncode": result.facts.get("returncode"),
            **result.facts,
            "stdout": result.stdout[:65536].decode(errors="replace"),
            "stderr": result.stderr[:65536].decode(errors="replace"),
        }


def _private_write(root: Path, relative: str, data: bytes) -> None:
    """Keep every compatibility input inside the publisher's private mode policy."""
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        message = "Compatibility input escapes its private destination"
        raise ValueError(message)
    parent = root
    for component in path.parts[:-1]:
        parent = parent / component
        parent.mkdir(mode=0o700, exist_ok=True)
    descriptor = open_directory(parent)
    try:
        write_at(directory=descriptor, name=path.name, data=data)
    finally:
        os.close(descriptor)


def _compatibility_names(
    root: Path,
    selection: ImageSelection,
    cases: Sequence[str],
) -> list[str]:
    names = [
        "image-selection.json",
        "bridge.env",
        "startup.py",
        "entrypoint.sh",
        "runtime.py",
        "batocera_gow/__init__.py",
    ]
    names.extend(
        entry.destination.as_posix()
        for entry in required_compiled_inputs(
            root=root,
            selection=selection,
            cases=cases,
        )
    )
    names.extend(required_compiled_artifacts(selection, cases))
    return names


def _compatibility_bytes(payload: bytes) -> bytes:
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        members = archive.getmembers()
        if (
            len(members) != 1
            or not members[0].isfile()
            or members[0].size > MAX_INPUT_BYTES
        ):
            message = "Image compatibility input is not one bounded regular file"
            raise ValueError(message)
        stream = archive.extractfile(members[0])
        if stream is None:
            message = "Image compatibility input has no bytes"
            raise ValueError(message)
        with stream:
            return stream.read(MAX_INPUT_BYTES + 1)


def _validate_container(container: str) -> None:
    if re.fullmatch(r"[a-f0-9]{64}", container) is None:
        message = "Compatibility inspection container identity unavailable"
        raise ValueError(message)


@dataclass
class _ImageInspection:
    command: Sequence[str]
    image: str
    owner: str

    def invoke(self, arguments: Sequence[str]) -> bytes:
        try:
            result = exchange(
                [*self.command, *arguments],
                b"",
                timeout=30,
                max_response_bytes=MAX_INPUT_BYTES + 1024 * 1024,
            )
        except RequestError as error:
            raise ImageCompatibilityError(arguments, error.exchange) from error
        if result.facts.get("returncode") != 0:
            raise ImageCompatibilityError(arguments, result)
        return result.stdout

    def create(self, name: str) -> str:
        return (
            self.invoke(
                (
                    "create",
                    "--pull",
                    "never",
                    "--name",
                    name,
                    "--label",
                    "io.gow.integration.owner=" + self.owner,
                    "--entrypoint",
                    "/usr/bin/python3",
                    self.image,
                    "--version",
                )
            )
            .decode()
            .strip()
        )

    def check_python(self, container: str, selection: ImageSelection) -> None:
        version = self.invoke(("start", "--attach", container)).decode().strip()
        minor = ".".join(str(part) for part in selection.python_minor)
        if not version.startswith("Python " + minor + "."):
            message = "Actual stock interpreter differs from development selection"
            raise ValueError(message)

    def copy_inputs(
        self,
        container: str,
        destination: Path,
        names: Sequence[str],
    ) -> list[str]:
        optional = "runtime-inputs.json"
        missing: list[str] = []
        try:
            payload = self.copy_archive(container, optional)
        except ImageCompatibilityError as error:
            missing.append(optional)
            _private_write(
                destination,
                "missing-1.json",
                json.dumps(error.facts).encode(),
            )
        else:
            _private_write(destination, optional, _compatibility_bytes(payload))
        for relative in dict.fromkeys(names):
            if missing and is_native_parent_compiled_input(Path(relative)):
                continue
            payload = self.copy_archive(container, relative)
            _private_write(destination, relative, _compatibility_bytes(payload))
        return missing

    def copy_archive(self, container: str, relative: str) -> bytes:
        return self.invoke(("cp", container + ":/opt/gow-full-x86/" + relative, "-"))

    def copy_legacy_native_inputs(self, container: str, destination: Path) -> None:
        """Inspect the actual legacy tree independently of the checkout roster."""
        payload = self.copy_archive(container, "native-parent-input")
        seen: set[Path] = set()
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
            for member in archive:
                path = Path(member.name)
                if (
                    len(seen) >= MAX_STAGE_FILES
                    or path.parts[:1] != ("native-parent-input",)
                    or ".." in path.parts
                    or path.as_posix() != member.name
                    or path in seen
                    or not (member.isfile() or member.isdir())
                ):
                    message = "Selected image native input archive is unsafe"
                    raise ValueError(message)
                seen.add(path)
                if not is_native_parent_compiled_input(path):
                    continue
                stream = archive.extractfile(member) if member.isfile() else None
                if stream is None or not 0 <= member.size <= MAX_INPUT_BYTES:
                    message = "Native image input is not a bounded regular file"
                    raise ValueError(message)
                with stream:
                    data = stream.read(MAX_INPUT_BYTES + 1)
                _private_write(destination, member.name, data)

    def stat(self, format_string: str, paths: Sequence[str]) -> bytes:
        # Separate disposable read-only inspection, never normal startup.
        # Docker removes this container only after exit.
        return self.invoke(
            (
                "run",
                "--pull",
                "never",
                "--rm",
                "--label",
                "io.gow.integration.owner=" + self.owner,
                "--network",
                "none",
                "--read-only",
                "--entrypoint",
                "/usr/bin/stat",
                self.image,
                format_string,
                *paths,
            )
        )

    def inspect_seed(self, destination: Path) -> None:
        seed = (
            self.stat(
                "--format=%F:%s",
                ("/opt/gow-full-x86/stock-share.tar",),
            )
            .decode()
            .strip()
        )
        kind, separator, size = seed.rpartition(":")
        if not separator or kind != "regular file" or not size.isdecimal():
            message = "Image stock SHARE seed is not an observed regular file"
            raise ValueError(message)
        _private_write(
            destination,
            "seed-presence.json",
            json.dumps({"regular": True, "size": int(size)}).encode(),
        )

    def inspect_dependencies(
        self,
        root: Path,
        selection: ImageSelection,
        destination: Path,
    ) -> None:
        dependencies = dependency_interface(root, selection)
        bindings = dependencies["bindings"]
        if not isinstance(bindings, dict):
            message = "Invalid dependency bindings"
            raise TypeError(message)
        observed = (
            self.stat(
                "--format=%n:%F",
                [str(value) for value in bindings.values()],
            )
            .decode()
            .splitlines()
        )
        if len(observed) != len(bindings) or any(
            line.endswith(":cannot stat") for line in observed
        ):
            message = "Actual image dependency output is unavailable"
            raise ValueError(message)
        _private_write(
            destination,
            "dependency-interface.json",
            json.dumps(dependencies).encode(),
        )
        declaration = dependencies.get("declaration")
        if not isinstance(declaration, str):
            message = "Dependency source continuity is unavailable"
            raise TypeError(message)
        _private_write(
            destination,
            ".source-inputs/build-assets/bridge.nix",
            declaration.encode(),
        )


def _inspection_record(
    destination: Path,
    image: str,
    selection: ImageSelection,
    missing: list[str],
) -> None:
    _private_write(
        destination,
        "image-inspection.json",
        json.dumps(
            {
                "image": image,
                "python_minor": list(selection.python_minor),
                "layout_paths": [
                    "startup.py",
                    "entrypoint.sh",
                    "runtime.py",
                    "batocera_gow/__init__.py",
                ],
                "missing_inputs": missing,
            }
        ).encode(),
    )


def _remove_container(
    inspection: _ImageInspection,
    container: str,
    original: BaseException | None,
) -> None:
    try:
        # Nonforce removal cannot manufacture settlement of a running actor.
        inspection.invoke(("rm", container))
    except (OSError, ValueError, RuntimeError) as cleanup:
        if original is None:
            raise
        details = getattr(original, "facts", None)
        retained = dict(details) if isinstance(details, dict) else {}
        retained["cleanup_failure"] = {
            "class": type(cleanup).__name__,
            "message": str(cleanup)[:8192],
            "facts": getattr(cleanup, "facts", {}),
        }
        original.__dict__["facts"] = retained
        original.add_note("Owned inspection-container removal also failed")


def inspect_image_runtime(  # noqa: PLR0913 - preserve the caller's keyword-only API
    *,
    command: Sequence[str],
    image: str,
    root: Path,
    destination: Path,
    selection: ImageSelection,
    cases: Sequence[str],
) -> Path:
    """Extract only declared compatibility inputs from an owned stopped container.

    The caller authorizes local Docker use. No application startup, image build,
    image save or SHARE copy occurs. Missing legacy records refuse rather than
    convert a source revision or interface label into compiled/dependency proof.
    """
    if re.fullmatch(r"sha256:[a-f0-9]{64}", image) is None:
        message = "Exact immutable image required for development inspection"
        raise ValueError(message)
    destination.mkdir(mode=0o700)
    name = "gow-dev-inspect-" + uuid.uuid4().hex
    inspection = _ImageInspection(command, image, uuid.uuid4().hex)
    container: str | None = None
    original: BaseException | None = None
    try:
        container = inspection.create(name)
        _validate_container(container)
        inspection.check_python(container, selection)
        names = _compatibility_names(root, selection, cases)
        missing = inspection.copy_inputs(container, destination, names)
        if missing and selection.display_backend == "stock-labwc":
            inspection.copy_legacy_native_inputs(container, destination)
        inspection.inspect_seed(destination)
        inspection.inspect_dependencies(root, selection, destination)
        _inspection_record(destination, image, selection, missing)
    except BaseException as error:
        original = error
        raise
    finally:
        if container is not None:
            _remove_container(inspection, container, original)
    return destination
