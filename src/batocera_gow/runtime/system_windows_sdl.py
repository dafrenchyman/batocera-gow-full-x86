"""Installed, device-free Windows SDL controls, never Winebus or physical proof."""

import base64
import json
import os
import stat
import struct
from collections.abc import Callable
from pathlib import Path

from .media_catalog import object_record
from .resources import RUNTIME_ROOT
from .selection import ImageSelection
from .stock_contract import StockContract
from .system_state import initialize
from .system_support import MAX_STREAM_BYTES, SystemSetup, mount_record
from .system_winebus import settle_wine

SDL_REVISION = "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
DOS_HEADER_BYTES = 64
PE_MACHINE_AMD64 = 0x8664
PE_OPTIONAL_64 = 0x20B
SUPPORT = RUNTIME_ROOT / "windows-support"
OBSERVER = SUPPORT / "windows-sdl-probe.exe"
PREFIX = Path("/userdata/system/.system-windows-sdl/prefix")
LEAVES = ("system/windows-sdl/virtual", "system/windows-sdl/empty")
STEPS = ("installed-support", "windows-observation", "owned-wine-settlement")
TRANSITIONS = (
    "raw_button_transitions",
    "mapped_button_transitions",
    "raw_axis_transitions",
    "mapped_axis_transitions",
)
COMPANIONS = (
    "probe.c",
    "CMakeLists.txt",
    "Dockerfile",
    "build-windows-sdl-probe.sh",
    "LICENSE",
    "SDL-LICENSE.txt",
    "BUILD-INFO.txt",
    "SDL-source.tar.gz",
)


def _integer(value: object, expected: int | None = None) -> int:
    if type(value) is not int or not isinstance(value, int) or value < 0:
        message = "Windows SDL integer observation missing"
        raise ValueError(message)
    if expected is not None and value != expected:
        message = "Windows SDL numeric observation differs"
        raise ValueError(message)
    return value


def validate_output(  # noqa: C901, PLR0912, PLR0915 - keep ordered raw/mapped predicates in one admission.
    payload: bytes, *, returncode: int, virtual: bool
) -> list[dict[str, object]]:
    """Require complete Windows protocol, actual exit and ordered consumer samples."""
    if not payload or len(payload) > MAX_STREAM_BYTES or not payload.endswith(b"\n"):
        message = "Windows SDL output is missing, oversized or incomplete"
        raise ValueError(message)
    records: list[dict[str, object]] = []
    try:
        for line in payload.splitlines():
            record = object_record(json.loads(line))
            if type(record.get("schema")) is not int or record.get("schema") != 1:
                message = "Windows SDL protocol schema differs"
                raise ValueError(message)
            records.append(record)
    except (UnicodeError, TypeError) as error:
        message = "Malformed Windows SDL protocol"
        raise ValueError(message) from error
    expected = (
        ["runtime", "device", "state", "state", "state", "summary", "self_test"]
        if virtual
        else ["runtime", "summary"]
    )
    if [record.get("event") for record in records] != expected:
        message = "Windows SDL records missing, unexpected or out of order"
        raise ValueError(message)
    if type(returncode) is not int or returncode != (0 if virtual else 2):
        message = "Windows SDL process did not reach its intentional exit"
        raise ValueError(message)
    runtime = records[0]
    hints = object_record(runtime.get("backend_hints"))
    version = object_record(runtime.get("sdl_version"))
    if (
        runtime.get("platform") != "Windows"
        or runtime.get("mode") != ("self_test" if virtual else "observe")
        or runtime.get("source_revision") != SDL_REVISION
        or version != {"major": 2, "minor": 32, "patch": 2}
        or any(type(value) is not int for value in version.values())
        or runtime.get("windows_message_pump") != "PeekMessage-DispatchMessage"
        or hints.get("SDL_DIRECTINPUT_ENABLED") != "0"
        or "SDL_JOYSTICK_DIRECTINPUT" in hints
        or "SDL_JOYSTICK_THREAD" not in hints
        or object_record(runtime.get("compiled_backends")).get("VIRTUAL") is not True
    ):
        message = "Windows pinned SDL runtime/build/hint identity differs"
        raise ValueError(message)
    _integer(runtime.get("duration_ms"), 15000 if virtual else 50)
    _integer(runtime.get("sample_interval_ms"), 10)
    summary = records[-2] if virtual else records[-1]
    _integer(summary.get("devices_seen"), 1 if virtual else 0)
    _integer(summary.get("recognized_devices_seen"), 1 if virtual else 0)
    for field in TRANSITIONS:
        _integer(summary.get(field), 2 if virtual else 0)
    for field in ("windows_messages", "rawinput_messages"):
        _integer(summary.get(field))
    if not virtual:
        return records
    device = records[1]
    instance = _integer(device.get("instance_id"))
    if (
        device.get("recognized") is not True
        or device.get("action") != "added"
        or device.get("open_error") is not None
        or not isinstance(device.get("mapping"), str)
        or not device["mapping"]
    ):
        message = "Windows SDL did not open exactly one mapped virtual controller"
        raise ValueError(message)
    for field, size in (
        ("raw_button_count", 21),
        ("raw_axis_count", 6),
        ("raw_hat_count", 0),
    ):
        _integer(device.get(field), size)
    for state, button, axis in zip(records[2:5], (0, 1, 0), (0, 16384, 0), strict=True):
        _integer(state.get("instance_id"), instance)
        for field, expected_value, size in (
            ("buttons", button, 21),
            ("raw_buttons", button, 21),
            ("axes", axis, 6),
            ("raw_axes", axis, 6),
        ):
            values = state.get(field)
            if not isinstance(values, list) or len(values) != size:
                message = "Windows SDL raw/mapped state dimensions differ"
                raise ValueError(message)
            if any(type(value) is not int for value in values) or values != [
                expected_value,
                *([0] * (size - 1)),
            ]:
                message = "Windows SDL ordered neutral/press/release sample differs"
                raise ValueError(message)
        if state.get("raw_hats") != []:
            message = "Windows SDL virtual controller unexpectedly has hats"
            raise ValueError(message)
    final = records[-1]
    _integer(final.get("instance_id"), instance)
    if (
        final.get("passed") is not True
        or final.get("scope") != "executable_sdl_sampling_only"
    ):
        message = "Windows SDL self-test did not complete successfully"
        raise ValueError(message)
    return records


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


def _observe(setup: SystemSetup, *, virtual: bool) -> dict[str, object]:
    wine = Path(StockContract(setup.selection).wine)
    arguments = ["--self-test"] if virtual else ["--duration-ms", "50"]
    argv = [str(wine), str(OBSERVER), *arguments]
    environment = {
        **setup.environment,
        "WINEPREFIX": str(PREFIX),
        "WINEARCH": "win64",
        "LD_LIBRARY_PATH": ":".join(
            ("/usr/lib", "/lib32", str(wine.parent.parent / "lib/wine"))
        ),
        "SDL_DIRECTINPUT_ENABLED": "0",
    }
    # The natural waiter can append its own receipt after the observer's.
    child_index = len(setup.children)
    result = setup.command(
        argv=argv,
        app=True,
        environment=environment,
        natural_wait_argv=(str(wine.with_name("wineserver")), "-w"),
    )
    observed: dict[str, object] = {
        "wine": str(wine),
        "argv": argv,
        "command": result.args,
        "prefix": str(PREFIX),
        "observer": str(OBSERVER),
        "installed": True,
        "returncode": result.returncode,
        "stdout_base64": base64.b64encode(result.stdout).decode("ascii"),
        "stderr_base64": base64.b64encode(result.stderr).decode("ascii"),
        "child": dict(setup.children[child_index]),
        "scope": "in-process-sdl" if virtual else "empty-observer",
    }
    # Keep the original child operands even when protocol admission fails.
    setup.observed["windows_sdl"] = observed
    observed["records"] = validate_output(
        result.stdout, returncode=result.returncode, virtual=virtual
    )
    observed["prefix_mount"] = mount_record(PREFIX)
    return observed


def run_case(
    identifier: str,
    setup: SystemSetup,
    step: Callable[[str, Callable[[], dict[str, object]]], None],
) -> None:
    """Run each isolated control through the common app identity and child owner."""
    if identifier not in LEAVES:
        message = "Unknown Windows SDL leaf"
        raise ValueError(message)
    step("installed-support", installed_support)
    setup.evidence.run("windows-sdl-home-prerequisite", lambda: initialize(setup))
    PREFIX.parent.mkdir(mode=0o700)
    os.chown(PREFIX.parent, setup.uid, setup.gid)
    step(
        "windows-observation",
        lambda: _observe(setup, virtual=identifier.endswith("/virtual")),
    )
    step("owned-wine-settlement", lambda: settle_wine(setup, PREFIX))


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
                or _integer(info.get("mode")) & 0o022
                or _integer(info.get("size")) <= 0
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
        if _integer(child.get(key)) <= 0:
            message = "Windows SDL owned child identity absent"
            raise ValueError(message)
    status = _integer(observed.get("returncode"))
    _integer(child.get("exit"), status)
    _original_stream(observed=observed, child=child, channel="stderr")
    records = validate_output(
        _original_stream(observed=observed, child=child, channel="stdout"),
        returncode=status,
        virtual=virtual,
    )
    if records != observed.get("records"):
        message = "Windows SDL retained raw and parsed observations disagree"
        raise ValueError(message)
