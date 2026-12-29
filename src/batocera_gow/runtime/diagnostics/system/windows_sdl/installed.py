"""Protected installed Windows SDL PE and static-build companion admission."""

import stat
import struct

from batocera_gow.runtime.diagnostics.system.contracts import MAX_STREAM_BYTES

from .contracts import (
    COMPANIONS,
    DOS_HEADER_BYTES,
    OBSERVER,
    PE_MACHINE_AMD64,
    PE_OPTIONAL_64,
    SDL_REVISION,
    SUPPORT,
)


def installed_support() -> dict[str, object]:
    """Require protected installed PE and matching pinned static-build companions."""
    files: dict[str, object] = {}
    for name in (OBSERVER.name, *COMPANIONS):
        path = SUPPORT / name
        info = path.lstat()
        maximum = 16 * 1024 * 1024 if name == "SDL-source.tar.gz" else 8 * 1024 * 1024
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_gid != 0
            or info.st_mode & 0o022
            or not 0 < info.st_size <= maximum
        ):
            message = "Required protected installed Windows SDL support is unavailable"
            raise ValueError(message)
        files[name] = {
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
            "size": info.st_size,
        }
    with OBSERVER.open("rb") as stream:
        header = stream.read(DOS_HEADER_BYTES)
        if len(header) != DOS_HEADER_BYTES or header[:2] != b"MZ":
            message = "Installed Windows SDL observer is not a PE"
            raise ValueError(message)
        offset = struct.unpack_from("<I", header, 60)[0]
        if not DOS_HEADER_BYTES <= offset <= OBSERVER.stat().st_size - 26:
            message = "Installed Windows SDL PE header differs"
            raise ValueError(message)
        stream.seek(offset)
        signature = stream.read(26)
    if (
        signature[:4] != b"PE\0\0"
        or struct.unpack_from("<H", signature, 4)[0] != PE_MACHINE_AMD64
        or struct.unpack_from("<H", signature, 24)[0] != PE_OPTIONAL_64
    ):
        message = "Installed Windows SDL observer must be AMD64 PE32+"
        raise ValueError(message)
    with (SUPPORT / "BUILD-INFO.txt").open("rb") as stream:
        data = stream.read(MAX_STREAM_BYTES + 1)
    if len(data) > MAX_STREAM_BYTES:
        message = "Installed Windows SDL build information exceeds bound"
        raise ValueError(message)
    build = data.decode("utf-8")
    if any(
        required not in build
        for required in (
            "SDL source: " + SDL_REVISION,
            "SDL linkage: static",
            "SDL version: 2.32.2",
            "x86_64-w64-mingw32-gcc",
        )
    ):
        message = "Installed Windows SDL static build identity differs"
        raise ValueError(message)
    return {
        "observer": str(OBSERVER),
        "format": "AMD64-PE32+",
        "sdl_revision": SDL_REVISION,
        "sdl_linkage": "static",
        "build_info": build,
        "files": files,
        "installed": True,
    }
