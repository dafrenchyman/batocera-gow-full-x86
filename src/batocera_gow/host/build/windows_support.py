"""Declared Windows support exports for ordinary images and binary reuse."""

import os
import shutil
import stat
import struct
import tarfile
from collections.abc import Callable, Sequence
from pathlib import Path

FIRST_USE_INPUTS = (
    ("tests/assets/windows-sdl-probe/xenia-first-use.c", "xenia-first-use.c"),
    ("tests/assets/windows-sdl-probe/CMakeLists.txt", "CMakeLists.txt"),
    ("tests/assets/windows-sdl-probe/Dockerfile", "Dockerfile"),
    ("scripts/build-windows-sdl-probe.sh", "build-windows-sdl-probe.sh"),
    ("LICENSE", "LICENSE"),
)
OBSERVER_INPUTS = (
    *FIRST_USE_INPUTS[1:],
    ("tests/assets/windows-sdl-probe/probe.c", "probe.c"),
)
WINDOWS_SUPPORT_INPUTS = (*FIRST_USE_INPUTS, OBSERVER_INPUTS[-1])
SDL_REVISION = "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
MAX_PE_BYTES = 8 * 1024 * 1024
MAX_SOURCE_ARCHIVE_BYTES = 16 * 1024 * 1024
DOS_HEADER_BYTES = 64
PE_MACHINE_AMD64 = 0x8664
PE_OPTIONAL_64 = 0x20B
MAX_SOURCE_ENTRIES = 8192
MAX_BUILD_INFO_BYTES = 65536


def _regular(path: Path, maximum: int) -> bytes:
    metadata = path.lstat()
    if not stat.S_ISREG(metadata.st_mode) or not 0 < metadata.st_size <= maximum:
        message = "Bounded regular Windows support input required"
        raise ValueError(message)
    return path.read_bytes()


def _inputs(
    project_root: Path, exported: Path, inputs: Sequence[tuple[str, str]]
) -> None:
    if not stat.S_ISDIR(exported.lstat().st_mode):
        message = "Unsafe Windows compiled-support export"
        raise ValueError(message)
    for source, destination in inputs:
        if (
            _regular(exported / destination, 1024 * 1024)
            != (project_root / source).read_bytes()
        ):
            message = "Windows compiled support requires matching build inputs"
            raise ValueError(message)


def _pe(binary: Path) -> None:
    metadata = binary.lstat()
    if (
        not stat.S_ISREG(metadata.st_mode)
        or not DOS_HEADER_BYTES <= metadata.st_size <= MAX_PE_BYTES
    ):
        message = "Bounded compiled Windows PE required"
        raise ValueError(message)
    with binary.open("rb") as stream:
        header = stream.read(DOS_HEADER_BYTES)
        if header[:2] != b"MZ":
            message = "Windows support is not a Windows executable"
            raise ValueError(message)
        offset = struct.unpack_from("<I", header, 60)[0]
        if not DOS_HEADER_BYTES <= offset <= metadata.st_size - 26:
            message = "Invalid Windows support PE header offset"
            raise ValueError(message)
        stream.seek(offset)
        signature = stream.read(26)
        if (
            signature[:4] != b"PE\0\0"
            or struct.unpack_from("<H", signature, 4)[0] != PE_MACHINE_AMD64
        ):
            message = "Windows support must be AMD64 PE"
            raise ValueError(message)
        if struct.unpack_from("<H", signature, 24)[0] != PE_OPTIONAL_64:
            message = "Windows support must be PE32+"
            raise ValueError(message)


def admit_first_use_export(project_root: Path, exported: Path) -> dict[str, object]:
    """Admit only Canary's actual first-use inputs, independently of SDL."""
    _inputs(project_root, exported, FIRST_USE_INPUTS)
    _pe(exported / "xenia-first-use.exe")
    _regular(exported / "BUILD-INFO.txt", MAX_BUILD_INFO_BYTES)
    return {
        "artifact": "windows-support/xenia-first-use.exe",
        "format": "AMD64-PE32+",
        "inputs": [destination for _, destination in FIRST_USE_INPUTS],
        "build_info": "BUILD-INFO.txt",
    }


def admit_observer_export(project_root: Path, exported: Path) -> dict[str, object]:
    """Admit SDL consumers without requiring Canary's unrelated executable."""
    _inputs(project_root, exported, OBSERVER_INPUTS)
    _pe(exported / "windows-sdl-probe.exe")
    build_info = _regular(exported / "BUILD-INFO.txt", MAX_BUILD_INFO_BYTES).decode(
        "utf-8"
    )
    for required in (
        "SDL source: " + SDL_REVISION,
        "SDL linkage: static",
        "SDL version: 2.32.2",
        "x86_64-w64-mingw32-gcc",
    ):
        if required not in build_info:
            message = "Matching pinned static SDL compiler/build information required"
            raise ValueError(message)
    _regular(exported / "SDL-LICENSE.txt", MAX_BUILD_INFO_BYTES)
    return {
        "artifact": "windows-support/windows-sdl-probe.exe",
        "format": "AMD64-PE32+",
        "inputs": [destination for _, destination in OBSERVER_INPUTS],
        "build_info": "BUILD-INFO.txt",
        "sdl_revision": SDL_REVISION,
        "sdl_linkage": "static",
        "sdl_license": "SDL-LICENSE.txt",
    }


def _source_archive(exported: Path) -> None:  # noqa: C901 - keep the bounded source/header/legal admission together.
    path = exported / "SDL-source.tar.gz"
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or not 0 < info.st_size <= MAX_SOURCE_ARCHIVE_BYTES
    ):
        message = "Bounded pinned SDL source archive required"
        raise ValueError(message)
    root = "SDL-" + SDL_REVISION
    wanted = {root + "/LICENSE.txt", root + "/include/SDL_version.h"}
    observed: dict[str, bytes] = {}
    total = 0
    try:
        with tarfile.open(path, "r:gz") as archive:
            for index, member in enumerate(archive):
                total += member.size
                if index >= MAX_SOURCE_ENTRIES or total > 256 * 1024 * 1024:
                    message = "SDL source archive exceeds declared bounds"
                    raise ValueError(message)
                if member.name != root and not member.name.startswith(root + "/"):
                    message = "SDL archive has another source revision"
                    raise ValueError(message)
                if member.name in wanted:
                    if (
                        not member.isfile()
                        or member.size > MAX_BUILD_INFO_BYTES
                        or member.name in observed
                    ):
                        message = "Unsafe SDL source/legal companion"
                        raise ValueError(message)
                    stream = archive.extractfile(member)
                    if stream is None:
                        message = "Missing SDL source/legal bytes"
                        raise ValueError(message)
                    with stream:
                        observed[member.name] = stream.read(MAX_BUILD_INFO_BYTES + 1)
    except tarfile.TarError as error:
        message = "Invalid SDL source archive"
        raise ValueError(message) from error
    if observed.get(root + "/LICENSE.txt") != _regular(
        exported / "SDL-LICENSE.txt", MAX_BUILD_INFO_BYTES
    ):
        message = "SDL source archive and license differ"
        raise ValueError(message)
    version = observed.get(root + "/include/SDL_version.h", b"")
    for declaration in (
        b"#define SDL_MAJOR_VERSION   2",
        b"#define SDL_MINOR_VERSION   32",
        b"#define SDL_PATCHLEVEL      2",
    ):
        if declaration not in version:
            message = "SDL source archive does not contain pinned version headers"
            raise ValueError(message)


def admit_windows_support_export(
    project_root: Path, exported: Path
) -> dict[str, object]:
    """Admit the complete private exporter output before ordinary-image staging."""
    info = exported.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or info.st_mode & 0o077
    ):
        message = "Windows support export must be private and caller-owned"
        raise ValueError(message)
    expected = {destination for _, destination in WINDOWS_SUPPORT_INPUTS} | {
        "xenia-first-use.exe",
        "windows-sdl-probe.exe",
        "BUILD-INFO.txt",
        "SDL-LICENSE.txt",
        "SDL-source.tar.gz",
    }
    if {path.name for path in exported.iterdir()} != expected:
        message = "Windows support export has missing or undeclared members"
        raise ValueError(message)
    for path in exported.iterdir():
        member = path.lstat()
        if (
            not stat.S_ISREG(member.st_mode)
            or member.st_uid != os.geteuid()
            or member.st_mode & 0o077
        ):
            message = "Windows support export members must be private and caller-owned"
            raise ValueError(message)
    first_use = admit_first_use_export(project_root, exported)
    observer = admit_observer_export(project_root, exported)
    _source_archive(exported)
    return {
        "first_use": first_use,
        "observer": observer,
        "sdl_source": "SDL-source.tar.gz",
    }


def stage_windows_support(
    *,
    project_root: Path,
    runtime_root: Path,
    export_root: Path,
    docker: Sequence[str],
    run: Callable[[Sequence[str]], str],
) -> dict[str, object]:
    """Build full support through the maintained exporter, never during admission."""
    if export_root.exists() or export_root.is_symlink():
        message = "Windows support build requires a fresh owned export"
        raise ValueError(message)
    run(
        [
            str(project_root / "scripts/build-windows-sdl-probe.sh"),
            *(argument for value in docker for argument in ("--docker-arg", value)),
            str(export_root),
        ]
    )
    record = admit_windows_support_export(project_root, export_root)
    destination = runtime_root / "windows-support"
    shutil.copytree(export_root, destination, symlinks=False)
    destination.chmod(0o755)
    for path in destination.iterdir():
        path.chmod(0o644)
    return record
