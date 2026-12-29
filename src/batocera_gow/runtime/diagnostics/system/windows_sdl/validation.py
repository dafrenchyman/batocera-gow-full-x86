"""Read-only admission of retained Windows SDL process and original output facts."""

import base64
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.contracts import MAX_STREAM_BYTES
from batocera_gow.runtime.emulators.media.catalog import object_record
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

from .contracts import COMPANIONS, OBSERVER, PREFIX, SDL_REVISION
from .protocol import observed_integer, validate_output


def _original_stream(
    observed: dict[str, object], child: dict[str, object], *, channel: str
) -> bytes:
    """Match the reported bytes to the observer's pre-cleanup stream receipt."""
    sample = object_record(child.get(channel))
    completion = object_record(child.get(channel + "_completion"))
    encoded = observed.get(channel + "_base64")
    if (
        not isinstance(encoded, str)
        or len(encoded) > 4 * ((MAX_STREAM_BYTES + 2) // 3)
        or sample.get("bytes_base64") != encoded
        or sample.get("truncated") is not False
        or child.get(channel + "_eof") is not True
        or completion.get("complete") is not True
    ):
        message = "Windows SDL original stream bytes or completion differ"
        raise ValueError(message)
    payload = base64.b64decode(encoded, validate=True)
    if len(payload) > MAX_STREAM_BYTES:
        message = "Windows SDL original stream exceeds the output bound"
        raise ValueError(message)
    return payload


def validate_observation(  # noqa: C901 - three fixed substeps share this retained consumer.
    identifier: str, name: str, observed: dict[str, object], selection: ImageSelection
) -> None:
    """Re-admit retained original records and actual process/EOF/settlement facts."""
    if name == "installed-support":
        if (
            observed.get("observer") != str(OBSERVER)
            or observed.get("installed") is not True
            or observed.get("format") != "AMD64-PE32+"
            or observed.get("sdl_revision") != SDL_REVISION
            or observed.get("sdl_linkage") != "static"
        ):
            message = "Installed Windows SDL support evidence missing"
            raise ValueError(message)
        build = observed.get("build_info")
        if not isinstance(build, str) or any(
            required not in build
            for required in (
                "SDL source: " + SDL_REVISION,
                "SDL linkage: static",
                "SDL version: 2.32.2",
                "x86_64-w64-mingw32-gcc",
            )
        ):
            message = "Original installed Windows SDL build identity absent"
            raise ValueError(message)
        files = object_record(observed.get("files"))
        for filename in (OBSERVER.name, *COMPANIONS):
            info = object_record(files.get(filename))
            if (
                info.get("uid") != 0
                or info.get("gid") != 0
                or observed_integer(info.get("mode")) & 0o022
                or observed_integer(info.get("size")) <= 0
            ):
                message = "Protected Windows SDL companion evidence missing"
                raise ValueError(message)
        return
    wine = StockContract(selection).wine
    if name == "owned-wine-settlement":
        if (
            observed.get("empty") is not True
            or observed.get("method") != "owned-container-pid1-waitpid-ECHILD"
            or object_record(observed.get("flush")).get("argv")
            != [str(Path(wine).with_name("wineserver")), "-w"]
            or object_record(observed.get("flush")).get("exit") != 0
        ):
            message = "Owned Windows SDL Wine settlement missing"
            raise ValueError(message)
        return
    virtual = identifier.endswith("/virtual")
    arguments = ["--self-test"] if virtual else ["--duration-ms", "50"]
    argv = [wine, str(OBSERVER), *arguments]
    command = observed.get("command")
    child = object_record(observed.get("child"))
    if (
        name != "windows-observation"
        or observed.get("argv") != argv
        or not isinstance(command, list)
        or command[-len(argv) :] != argv
        or child.get("argv") != command
        or "natural_wait_for_pid" in child
        or observed.get("wine") != wine
        or observed.get("prefix") != str(PREFIX)
        or observed.get("observer") != str(OBSERVER)
        or observed.get("installed") is not True
        or child.get("app") is not True
        or object_record(observed.get("prefix_mount")).get("executable") is not True
    ):
        message = "Actual installed Windows SDL child/EOF evidence differs"
        raise ValueError(message)
    for key in ("pid", "start"):
        if observed_integer(child.get(key)) <= 0:
            message = "Windows SDL owned child identity absent"
            raise ValueError(message)
    status = observed_integer(observed.get("returncode"))
    observed_integer(child.get("exit"), status)
    _original_stream(observed=observed, child=child, channel="stderr")
    records = validate_output(
        _original_stream(observed=observed, child=child, channel="stdout"),
        returncode=status,
        virtual=virtual,
    )
    if records != observed.get("records"):
        message = "Windows SDL retained raw and parsed observations disagree"
        raise ValueError(message)
