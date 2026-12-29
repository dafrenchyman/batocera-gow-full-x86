"""Bounded selected-Wine observations, separate from guest and client acceptance."""

import json
import os
from pathlib import Path

from batocera_gow.runtime.emulators.xenia import process as xenia_process
from batocera_gow.runtime.emulators.xenia.install import selected_canary_command
from batocera_gow.runtime.selection import ImageSelection

OBSERVER = Path("/opt/gow-full-x86/windows-support/windows-sdl-probe.exe")
# The separately installed helper owns only Canary's first-use question.
FIRST_USE = Path("/opt/gow-full-x86/windows-support/xenia-first-use.exe")
# Public SDL source commit, not a credential.
SDL_REVISION = "e11183ea6caa3ae4895f4bc54cad2bbb0e365417"  # pragma: allowlist secret
MAX_BYTES = 1024 * 1024
PROC_MAP_FIELDS = 6
MAX_PREFIX_PROCESSES = 64
PRESSED_AXIS_THRESHOLD = -16000
WAITING_FOR_NEUTRAL = 0
WAITING_FOR_PRESS = 1
WAITING_FOR_RELEASE = 2
RELEASE_OBSERVED = 3
MIN_INPUT_TRANSITIONS = 2


def observer_environment(pid: int) -> dict[str, str]:
    """Reuse generated guest policy, not its one-shot inherited server FD token."""
    environment = xenia_process.process_environment(pid)
    # New subprocesses close that descriptor; Wine must reconnect to this prefix.
    environment.pop("WINESERVERSOCKET", None)
    return environment


def gpu_libraries(
    pid: int, *, injected: Path = Path("/usr/nvidia/lib")
) -> dict[str, object]:
    """Bind live guest mappings to injected CUDA, Vulkan driver and dependencies.

    The bounded procfs observation rejects any mapped stock CUDA lookalike.
    This is loader evidence, not a claim of renderer or guest correctness.
    """
    with Path(f"/proc/{pid}/maps").open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        message = "Xenia mapped libraries exceed bound"
        raise ValueError(message)
    paths = {
        Path(os.fsdecode(fields[5]))
        for line in payload.splitlines()
        if len(fields := line.split(maxsplit=5)) == PROC_MAP_FIELDS
        and fields[5].startswith(b"/")
    }
    cuda = [path for path in paths if path.name.startswith("libcuda.so")]
    driver = [path for path in paths if path.name.startswith("libGLX_nvidia.so")]
    dependencies = sorted(
        path.name
        for path in paths
        if path.name.startswith("libnvidia-") and path.parent.samefile(injected)
    )
    if (
        len(cuda) != 1
        or not cuda[0].samefile(injected / "libcuda.so.1")
        or len(driver) != 1
        or not driver[0].samefile(injected / "libGLX_nvidia.so.0")
        or not dependencies
    ):
        message = "Xenia did not map only injected CUDA, Vulkan driver and dependencies"
        raise ValueError(message)
    return {
        "status": "passed",
        "cuda": cuda[0].name,
        "vulkan_driver": driver[0].name,
        "injected_dependencies": dependencies,
    }


def process_observations(
    rom: str, *, selection: ImageSelection
) -> list[dict[str, object]]:
    """Retain bounded non-media command shapes from this exact owned prefix."""
    rows: list[dict[str, object]] = []
    for pid in xenia_process.prefix_processes():
        path = Path("/proc") / str(pid)
        try:
            with (path / "cmdline").open("rb") as stream:
                payload = stream.read(MAX_BYTES + 1)
            if len(payload) > MAX_BYTES:
                message = "Owned Wine process command exceeds bound"
                raise ValueError(message)
            command = os.fsdecode(payload).rstrip("\0").split("\0")
            executable = (path / "exe").resolve(strict=True)
            fields = (path / "stat").read_text().rsplit(")", 1)[1].split()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        rows.append(
            {
                "pid": pid,
                "parent": int(fields[1]),
                "start": int(fields[19]),
                "executable": str(executable)
                if str(executable).startswith(
                    ("/usr/", str(xenia_process.PREFIX) + "/")
                )
                else "other",
                "selected_command": selected_canary_command(
                    command, rom, selection=selection
                ),
                "command_shape": [
                    "selected-rom"
                    if arg.removeprefix("z:").removeprefix("Z:").replace("\\", "/")
                    == rom
                    else str(xenia_process.CANARY)
                    if arg.removeprefix("z:").removeprefix("Z:").replace("\\", "/")
                    == str(xenia_process.CANARY)
                    else arg
                    if arg.startswith("/usr/")
                    else "other"
                    for arg in command
                ],
            }
        )
        if len(rows) > MAX_PREFIX_PROCESSES:
            message = "Owned Xenia prefix process observation exceeds bound"
            raise ValueError(message)
    return rows


def observer_records(payload: bytes, *, complete: bool) -> list[dict[str, object]]:
    """Parse finite JSONL without accepting errors, virtual input or stale summaries."""
    if len(payload) > MAX_BYTES:
        message = "Windows observer exceeds bound"
        raise ValueError(message)
    lines = payload.splitlines()
    if payload and not payload.endswith(b"\n"):
        if complete:
            message = "Windows observer has an incomplete record"
            raise ValueError(message)
        lines = lines[:-1]
    records: list[dict[str, object]] = []
    for line in lines:
        value: object = json.loads(line)
        if (
            not isinstance(value, dict)
            or value.get("schema") != 1
            or value.get("event") not in ("runtime", "device", "state", "summary")
        ):
            message = "Windows observer failed or returned an unexpected record"
            raise ValueError(message)
        records.append({str(key): item for key, item in value.items()})
    if records:
        runtime = records[0]
        if (
            runtime.get("event") != "runtime"
            or runtime.get("mode") != "observe"
            or runtime.get("source_revision") != SDL_REVISION
            or runtime.get("sdl_version") != {"major": 2, "minor": 32, "patch": 2}
            or "SDL_DIRECTINPUT_ENABLED" not in _record(runtime.get("backend_hints"))
        ):
            message = "Windows observer runtime metadata differs"
            raise ValueError(message)
    if complete and (
        not records
        or records[-1].get("event") != "summary"
        or sum(row.get("event") == "runtime" for row in records) != 1
        or sum(row.get("event") == "summary" for row in records) != 1
    ):
        message = "Windows observer final summary missing or ambiguous"
        raise ValueError(message)
    return records


def _record(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        message = "Windows observer object missing"
        raise ValueError(message)  # noqa: TRY004 - Malformed wire values use the parser's ValueError contract.
    return {str(key): item for key, item in value.items()}


def _integer(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        message = "Windows observer numeric sample missing"
        raise ValueError(message)  # noqa: TRY004 - Malformed wire values use the parser's ValueError contract.
    return value


def observed_input(payload: bytes, returncode: int) -> dict[str, object]:
    """Require one real recognized device and ordered sampled press/axis/release.

    This proves this observer's Windows SDL samples, not Xenia's guest response.
    Raw samples must change too; aggregate counters or discovery alone cannot pass.
    """
    records = observer_records(payload, complete=True)
    devices = [row for row in records if row["event"] == "device"]
    if returncode != 0 or len(devices) != 1 or devices[0].get("recognized") is not True:
        message = "Windows observer needs one recognized real controller"
        raise ValueError(message)
    instance = devices[0].get("instance_id")
    phase = WAITING_FOR_NEUTRAL
    raw_neutral: tuple[object, object] | None = None
    sampled: list[dict[str, object]] = []
    for row in records:
        if row["event"] != "state" or row.get("instance_id") != instance:
            continue
        buttons, axes = row.get("buttons"), row.get("axes")
        if (
            not isinstance(buttons, list)
            or not buttons
            or not isinstance(axes, list)
            or not axes
        ):
            continue
        neutral = buttons[0] == 0 and axes[0] == 0
        raw = row.get("raw_buttons"), row.get("raw_axes")
        if phase == WAITING_FOR_NEUTRAL and neutral:
            raw_neutral = raw
            phase = WAITING_FOR_PRESS
            sampled.append(row)
        elif (
            phase == WAITING_FOR_PRESS
            and buttons[0] == 1
            and _integer(axes[0]) < PRESSED_AXIS_THRESHOLD
            and raw_neutral is not None
            and raw[0] != raw_neutral[0]
            and raw[1] != raw_neutral[1]
        ):
            phase = WAITING_FOR_RELEASE
            sampled.append(row)
        elif phase == WAITING_FOR_RELEASE and neutral and raw == raw_neutral:
            phase = RELEASE_OBSERVED
            sampled.append(row)
    summary = records[-1]
    if phase != RELEASE_OBSERVED or any(
        _integer(summary.get(key)) < MIN_INPUT_TRANSITIONS
        for key in (
            "raw_button_transitions",
            "mapped_button_transitions",
            "raw_axis_transitions",
            "mapped_axis_transitions",
        )
    ):
        message = "Windows observer lacks sampled raw/mapped press-axis-release"
        raise ValueError(message)
    return {
        "status": "passed",
        "mode": "real-device-observe",
        "source_revision": SDL_REVISION,
        "recognized_devices": 1,
        "sampled_press_axis_release": True,
        "backend_hints": _record(records[0].get("backend_hints")),
        "samples": [
            {
                key: row[key]
                for key in ("instance_id", "raw_buttons", "raw_axes", "buttons", "axes")
            }
            for row in sampled
        ],
        "guest_response": "not-established-by-observer",
    }
