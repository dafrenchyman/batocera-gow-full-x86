"""Bounded backend identity observations for owned emulator diagnostics."""

import ctypes
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from batocera_gow.runtime.diagnostics.emulators.configuration import MAX_METADATA_BYTES
from batocera_gow.runtime.diagnostics.emulators.metadata.command import metadata_output
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.media.catalog import (
    DUCKSTATION_PACKAGE_SOURCE,
    XEMU_PACKAGE_SOURCE,
    EmulatorCase,
)
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.ctypes_abi import StructureFields


class CoreInfo(ctypes.Structure):
    """The stable libretro retro_system_info ABI, queried without retro_init."""

    _fields_: ClassVar["StructureFields"] = [
        ("library_name", ctypes.c_char_p),
        ("library_version", ctypes.c_char_p),
        ("valid_extensions", ctypes.c_char_p),
        ("need_fullpath", ctypes.c_bool),
        ("block_extract", ctypes.c_bool),
    ]
    # ctypes' metaclass creates and initializes these native field descriptors.
    library_name: bytes | None  # pyright: ignore[reportUninitializedInstanceVariable]
    library_version: bytes | None  # pyright: ignore[reportUninitializedInstanceVariable]


def parse_retroarch_version(metadata: str) -> str:
    """Extract one stock ``Version:`` record, never compiler or build-date numbers.

    Args:
        metadata: Captured output from the packaged RetroArch ``--version``.

    Returns:
        The numeric RetroArch version without its build date.

    Raises:
        ProbeError: If the version record is missing, malformed or duplicated.
    """
    records = [line for line in metadata.splitlines() if line.startswith("Version:")]
    require(len(records) == 1, "Actual RetroArch version metadata missing or ambiguous")
    version = re.fullmatch(
        r"Version: ([0-9]+\.[0-9]+\.[0-9]+) "
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
        r"(?:[1-9]|[12][0-9]|3[01]) [0-9]{4}",
        records[0],
    )
    if version is None:
        message = "Actual RetroArch version metadata malformed"
        raise ProbeError(message)
    return version.group(1)


def backend_versions(
    case: EmulatorCase,
    *,
    directory: Path | None = None,
) -> dict[str, str]:
    """Read stock metadata only; this never launches content or supplies exit proof."""
    stdout, stderr, code = metadata_output(
        ["/usr/bin/retroarch", "--version"],
        role="retroarch",
        directory=directory,
    )
    if code:
        raise subprocess.CalledProcessError(
            code,
            ["/usr/bin/retroarch", "--version"],
            output=stdout,
            stderr=stderr,
        )
    version = parse_retroarch_version(
        (stdout + b"\n" + stderr).decode("utf-8", errors="replace")
    )
    core = ctypes.CDLL(case.core_path)
    core.retro_get_system_info.argtypes = [ctypes.POINTER(CoreInfo)]
    core.retro_get_system_info.restype = None
    info = CoreInfo()
    core.retro_get_system_info(ctypes.byref(info))
    name = info.library_name.decode("ascii") if info.library_name else ""
    core_version = info.library_version.decode("ascii") if info.library_version else ""
    require(name == case.library, "Actual core library identity differs")
    require(
        re.fullmatch(r"[A-Za-z0-9 ._+()/-]{1,80}", core_version),
        "Actual core version metadata missing",
    )
    return {
        "retroarch_version": version,
        "core_library": name,
        "core_version": core_version,
    }


def parse_duckstation_version(output: str, exit_code: int) -> dict[str, object]:
    """Select one complete version record without retaining surrounding diagnostics.

    The pinned Qt parser returns EXIT_FAILURE for informational mode.
    Package-source provenance never fills missing runtime observations.

    Args:
        output: Captured streams separated by a newline at their boundary.
        exit_code: Observed informational command status, which must be one.

    Returns:
        The safe version record and its tag/branch, including blank SCM fields.

    Raises:
        ProbeError: If the status differs or version records are absent,
            malformed or duplicated.
    """
    records = [
        line
        for line in output.splitlines()
        if line.lstrip().startswith("DuckStation Version")
    ]
    require(len(records) == 1, "Actual DuckStation metadata missing or ambiguous")
    match = re.fullmatch(
        r"DuckStation Version ([A-Za-z0-9._+-]{0,80}) \(([A-Za-z0-9._+-]{0,80})\)",
        records[0],
    )
    if exit_code != 1 or match is None:
        message = "Actual DuckStation metadata malformed"
        raise ProbeError(message)
    return {
        "argument": "-version",
        "exit_code": exit_code,
        "output": records[0],
        "tag": match[1],
        "branch": match[2],
    }


def duckstation_identity(
    selection: ImageSelection = LEGACY_SELECTION,
    *,
    directory: Path | None = None,
) -> dict[str, object]:
    """Observe installed Qt metadata without content, a display or firmware."""
    stdout, stderr, code = metadata_output(
        ["/usr/bin/duckstation-qt", "-version"],
        role="duckstation",
        directory=directory,
        environment={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    return {
        "variant": "duckstation-qt",
        "executable": "/usr/bin/duckstation-qt",
        "reported_version": parse_duckstation_version(
            (stdout + b"\n" + stderr).decode("utf-8", errors="replace"), code
        ),
        "package_source": dict(DUCKSTATION_PACKAGE_SOURCE)
        if selection.release == "43.1"
        else None,
    }


def parse_xemu_version(output: str, exit_code: int) -> dict[str, object]:
    """Select unique early xemu records, ignoring unrelated bounded diagnostics.

    A failed SDL startup can print these records too. Only successful completion
    of the separate informational helper supplies this metadata observation.
    """
    require(exit_code == 0, "Actual xemu metadata helper failed")
    require(len(output) <= MAX_METADATA_BYTES, "Actual xemu metadata exceeds limit")
    fields = {}
    patterns = {
        "xemu_version": r"[0-9]+\.[0-9]+\.[0-9]+",
        "xemu_commit": r"[a-f0-9]{40}",
        "xemu_date": r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) "
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
        r"(?:[1-9]|[12][0-9]|3[01]) [0-9]{2}:[0-9]{2}:[0-9]{2} "
        r"(?:AM|PM) UTC [0-9]{4}",
    }
    for key, pattern in patterns.items():
        records = [
            line for line in output.splitlines() if line.lstrip().startswith(key)
        ]
        require(len(records) == 1, "Actual xemu metadata missing or ambiguous")
        match = re.fullmatch(key + ": (" + pattern + ")", records[0])
        if match is None:
            message = "Actual xemu metadata malformed"
            raise ProbeError(message)
        fields[key] = match[1]
    return {
        "argument": "-version",
        "exit_code": exit_code,
        "disposable_config": True,
        "version": fields["xemu_version"],
        "revision": fields["xemu_commit"],
        "date": fields["xemu_date"],
    }


def xemu_identity(
    directory: Path,
    selection: ImageSelection = LEGACY_SELECTION,
    *,
    native_desktop: Desktop | None = None,
) -> dict[str, object]:
    """Run stock metadata with a private config on the authenticated display.

    Native callers borrow the listener-validated display opened from the pinned
    root session receipt. Legacy callers retain their required cookie environment.
    Startup saves settings even in informational mode, so the owned temporary
    directory isolates the game's configuration. This function does not close the
    borrowed display.
    """
    if selection.display_backend == "stock-labwc":
        require(
            native_desktop is not None
            and native_desktop.display is not None
            and native_desktop.native_compositor is not None
            and native_desktop.native_compositor.valid(),
            "Authenticated native X11 listener required for xemu metadata",
        )
    else:
        require(
            os.environ.get("DISPLAY") and os.environ.get("XAUTHORITY"),
            "Authenticated native X11 required for xemu metadata",
        )
    with tempfile.TemporaryDirectory(
        prefix="xemu-metadata-", dir=directory
    ) as temporary:
        stdout, stderr, code = metadata_output(
            [
                "/usr/bin/xemu",
                "-config_path",
                str(Path(temporary) / "xemu.toml"),
                "-version",
            ],
            role="xemu",
            directory=directory,
        )
        version = parse_xemu_version(
            (stdout + b"\n" + stderr).decode("utf-8", errors="replace"), code
        )
    return {
        "variant": "xemu",
        "executable": "/usr/bin/xemu",
        "reported_version": version,
        "package_source": dict(XEMU_PACKAGE_SOURCE)
        if selection.release == "43.1"
        else None,
    }
