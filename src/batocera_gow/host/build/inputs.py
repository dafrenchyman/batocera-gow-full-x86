"""One source manifest for ordinary packaging and coherent development runs."""

import json
import os
import stat
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from batocera_gow.host.build.windows_support import (
    FIRST_USE_INPUTS,
    OBSERVER_INPUTS,
    WINDOWS_SUPPORT_INPUTS,
)
from batocera_gow.runtime.selection import ImageSelection

LAYOUT_VERSION = 1
MAX_INPUT_BYTES = 4 * 1024 * 1024
MAX_STAGE_BYTES = 64 * 1024 * 1024
MAX_STAGE_FILES = 4096
PRESERVED_PATHS = (
    "stock-share.tar",
    "bridge.env",
    "image-selection.json",
    "native-parent-input",
    "parent-input",
    "windows-support",
    ".build-inputs",
    "runtime-inputs.json",
)
DEPENDENCY_INPUTS = ("build-assets/bridge.nix", "build-assets/builder.Dockerfile")
_EXCLUDED = {"__pycache__", ".git", ".venv", ".env", ".DS_Store"}


@dataclass(frozen=True)
class RuntimeInput:
    """A regular project input and its path relative to the installed runtime."""

    source: Path
    destination: Path


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def read_input(path: Path) -> bytes:
    """Read one bounded regular input, refusing links and concurrent replacement."""
    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
    ) as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_INPUT_BYTES:
            message = "Runtime input must be a bounded regular file"
            raise ValueError(message)
        data = stream.read(MAX_INPUT_BYTES + 1)
        after = os.fstat(stream.fileno())
    if (
        len(data) > MAX_INPUT_BYTES
        or _identity(before) != _identity(after)
        or _identity(path.lstat()) != _identity(after)
    ):
        message = "Runtime input changed while staging"
        raise ValueError(message)
    return data


def _files(directory: Path) -> list[Path]:
    if directory.is_symlink() or not directory.is_dir():
        message = "Runtime source directory must not be redirected"
        raise ValueError(message)
    files: list[Path] = []
    with os.scandir(directory) as entries:
        for entry in entries:
            path = Path(entry.path)
            if (
                path.name in _EXCLUDED
                or path.name.startswith(".env.")
                or path.suffix in (".pyc", ".pyo", ".tar", ".gz", ".zip", ".7z")
            ):
                continue
            info = entry.stat(follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                files.extend(_files(path))
            elif stat.S_ISREG(info.st_mode):
                files.append(path)
            else:
                message = "Runtime inputs cannot contain links or special files"
                raise ValueError(message)
            if len(files) > MAX_STAGE_FILES:
                message = "Runtime input enumeration exceeds its file allowance"
                raise ValueError(message)
    return sorted(files)


def _input_fixtures(root: Path) -> list[RuntimeInput]:
    entries: list[RuntimeInput] = []
    for path in sorted((root / "tests/assets/input").iterdir()):
        if path.name in _EXCLUDED or path.name.startswith(".env."):
            continue
        if path.is_symlink():
            message = "Input fixture cannot be a link"
            raise ValueError(message)
        if path.is_file():
            entries.append(RuntimeInput(path, Path(path.name)))
    return entries


def runtime_inputs(root: Path, selection: ImageSelection) -> tuple[RuntimeInput, ...]:
    """Enumerate installed mutable source and selected native source/legal inputs.

    Runtime modules are discovered recursively, so adding a scenario needs no
    second module allowlist. Compiled and generated image content is separate.
    """
    root = root.resolve()
    entries = [
        RuntimeInput(
            root / "src/batocera_gow/__init__.py", Path("batocera_gow/__init__.py")
        )
    ]
    trees = [
        ("src/batocera_gow/runtime", "batocera_gow/runtime"),
        ("build-assets/runtime", "."),
    ]
    if selection.display_backend == "stock-labwc":
        trees.append(("build-assets/native-parent-input", "native-parent-input"))
    for source, destination in trees:
        directory = root / source
        entries.extend(
            RuntimeInput(path, Path(destination) / path.relative_to(directory))
            for path in _files(directory)
        )
    entries.extend(_input_fixtures(root))
    entries.append(RuntimeInput(root / "LICENSE", Path("LICENSE")))
    if selection.display_backend == "stock-labwc":
        entries.append(
            RuntimeInput(root / "LICENSE", Path("parent-input/PROJECT-LICENSE"))
        )
    for entry in entries:
        if entry.source.resolve() != entry.source:
            message = "Runtime source path must not be redirected"
            raise ValueError(message)
    destinations = [entry.destination for entry in entries]
    if len(entries) > MAX_STAGE_FILES or len(set(destinations)) != len(destinations):
        message = "Runtime manifest is oversized or has conflicting destinations"
        raise ValueError(message)
    return tuple(entries)


def is_native_parent_compiled_input(path: Path) -> bool:
    """Identify the native pointer source, public headers and build declarations."""
    return path.parts[:1] == ("native-parent-input",) and (
        path.suffix in (".c", ".h") or path.name == "build.sh"
    )


def compiled_inputs(root: Path, selection: ImageSelection) -> tuple[RuntimeInput, ...]:
    """Identify bounded source/header/build inputs required by stable artifacts."""
    root = root.resolve()
    entries = [
        RuntimeInput(root / source, Path("windows-support") / destination)
        for source, destination in WINDOWS_SUPPORT_INPUTS
    ]
    if selection.display_backend == "stock-labwc":
        directory = root / "build-assets/native-parent-input"
        for path in _files(directory):
            destination = Path("native-parent-input") / path.relative_to(directory)
            if is_native_parent_compiled_input(destination):
                entries.append(RuntimeInput(path, destination))
        entries.extend(
            RuntimeInput(
                root / "build-assets/runtime/parent-input" / name,
                Path("parent-input") / name,
            )
            for name in ("receiver.c", "build.sh")
        )
        entries.append(
            RuntimeInput(root / "LICENSE", Path("parent-input/PROJECT-LICENSE"))
        )
    return tuple(entries)


def stage_project_inputs(
    *, root: Path, destination: Path, selection: ImageSelection
) -> tuple[str, ...]:
    """Create one fresh source stage; never compile or replace an existing stage."""
    destination.mkdir(mode=0o700)
    entries = runtime_inputs(root, selection)
    total = 0
    for entry in entries:
        data = read_input(entry.source)
        total += len(data)
        if total > MAX_STAGE_BYTES:
            message = "Runtime source stage exceeds its byte allowance"
            raise ValueError(message)
        target = destination / entry.destination
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if entry.source.stat().st_mode & 0o111 else 0o644)
    # Preserve available build declarations for later direct comparison. A
    # deliberately minimal build fixture may lack these; development refuses it.
    for source in DEPENDENCY_INPUTS:
        path = root / source
        if path.exists():
            target = destination / ".build-inputs" / source
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(read_input(path))
            target.chmod(0o644)
    names = tuple(entry.destination.as_posix() for entry in entries)
    record = {
        "layout_version": LAYOUT_VERSION,
        "selection": selection.record(),
        "python_minor": list(selection.python_minor),
        "inputs": names,
        "preserved": PRESERVED_PATHS,
        "dependency_inputs": DEPENDENCY_INPUTS,
    }
    (destination / "runtime-inputs.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    (destination / "runtime-inputs.json").chmod(0o644)
    for directory in destination.rglob("*"):
        if directory.is_dir():
            directory.chmod(0o755)
    destination.chmod(0o755)
    return names


def requires_parent_receiver(cases: Sequence[str]) -> bool:
    """Only Wayland parent consumers execute the project native receiver."""
    return any(
        case.startswith("parent-input/") and case.endswith("[wayland]")
        for case in cases
    )


def required_compiled_inputs(
    *, root: Path, selection: ImageSelection, cases: Sequence[str]
) -> tuple[RuntimeInput, ...]:
    """Select owned build inputs actually consumed by these admitted recipes."""
    first_use = any(case.startswith("xenia/") for case in cases)
    observer = first_use or any(
        case.startswith("system/windows-sdl/") for case in cases
    )
    windows = (
        {destination for _, destination in FIRST_USE_INPUTS} if first_use else set()
    )
    if observer:
        windows.update(destination for _, destination in OBSERVER_INPUTS)
    receiver = requires_parent_receiver(cases)
    return tuple(
        entry
        for entry in compiled_inputs(root, selection)
        if (
            entry.destination.parts[0] != "windows-support"
            or entry.destination.name in windows
        )
        and (entry.destination.parts[0] != "parent-input" or receiver)
    )


def required_compiled_artifacts(
    selection: ImageSelection, cases: Sequence[str]
) -> tuple[str, ...]:
    """Name image binaries/build records needed by the selected real consumers."""
    artifacts: list[str] = []
    if selection.display_backend == "stock-labwc":
        artifacts.extend(
            (
                "native-parent-input/parent-pointer.so",
                "native-parent-input/build-info.txt",
            )
        )
    if requires_parent_receiver(cases):
        artifacts.extend(
            ("parent-input/native-receiver", "parent-input/build-info.txt")
        )
    if any(case.startswith("xenia/") for case in cases):
        artifacts.append("windows-support/xenia-first-use.exe")
    if any(case.startswith(("xenia/", "system/windows-sdl/")) for case in cases):
        artifacts.extend(
            (
                "windows-support/windows-sdl-probe.exe",
                "windows-support/BUILD-INFO.txt",
                "windows-support/SDL-LICENSE.txt",
            )
        )
    return tuple(artifacts)
