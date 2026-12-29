"""Bounded native startup observation."""

import os
import re
import select
import subprocess
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)

MAX_PROCESS_ID = (1 << 31) - 1


MAX_USER_ID = (1 << 32) - 2


PROCESS_TABLE_COLUMNS = 4


SCRIPT_ACTION_INDEX = 2


STARTUP_FAILURES = {
    (
        "gow-full-x86: Wolf session Pulse server, sink and source are required"
    ): "runtime-audio-contract",
    "gow-full-x86: Wolf WAYLAND_DISPLAY is missing": "runtime-wayland-display-missing",
    "gow-full-x86: Wolf XDG_RUNTIME_DIR is missing": "runtime-directory-missing",
    (
        "gow-full-x86: authenticated Xwayland readiness timed out after ten seconds"
    ): "runtime-xwayland-timeout",
    "gow-full-x86: D-Bus readiness timed out": "runtime-dbus-timeout",
    (
        "gow-full-x86: hotkeygen reload-handler readiness timed out"
    ): "runtime-hotkeys-timeout",
    (
        "gow-full-x86: required process exited: "
        "['/usr/bin/python3', '/opt/gow-full-x86/runtime.py', 'hotkeys']"
    ): "runtime-required-hotkeys-exited",
    (
        "gow-input-transport: input transport readiness timed out"
    ): "transport-readiness-timeout",
    (
        "gow-input-transport: input worker closed while application remained running"
    ): "transport-worker-closed",
}


STARTUP_ROLES = (
    "supervisor",
    "input-worker",
    "runtime-entrypoint",
    "runtime-session",
    "runtime-hotkeys",
    "runtime-frontend",
    "runtime-native-client",
    "stock-hotkeys",
    "stock-udev",
    "frontend-observer",
    "receiver-probe",
    "emulator-probe",
    "stock-launcher",
    "retroarch",
    "duckstation-qt",
    "xemu",
    "xwayland",
    "session-bus",
    "window-manager",
    "emulationstation",
)


STARTUP_OUTPUT_BYTES = 64 * 1024


STARTUP_PROCESS_LIMIT = 64


def _startup_state(state: dict[str, object]) -> None:
    """Accept only complete fixed startup state and bounded numeric identities."""
    if set(state) != {
        "running",
        "paused",
        "restarting",
        "dead",
        "oom_killed",
        "exit_code",
        "pid",
    } or any(
        type(state.get(key)) is not bool
        for key in ("running", "paused", "restarting", "dead", "oom_killed")
    ):
        msg = "Invalid startup state observation"
        raise NativeError(msg)
    for key in ("exit_code", "pid"):
        number_value = state.get(key)
        if type(number_value) is not int or not 0 <= number_value <= MAX_PROCESS_ID:
            msg = "Invalid startup numeric state"
            raise NativeError(msg)


def _startup_roles(processes: dict[str, object]) -> None:
    """Accept only known process roles and numeric identities, never process args."""
    roles = sequence(processes["roles"])
    if len(roles) > STARTUP_PROCESS_LIMIT or (
        processes["status"] == "unavailable" and roles
    ):
        msg = "Invalid startup process count"
        raise NativeError(msg)
    for raw_role in roles:
        role = record(raw_role)
        if (
            set(role) != {"role", "pid", "parent_pid", "uid"}
            or role.get("role") not in STARTUP_ROLES
        ):
            msg = "Invalid startup process role"
            raise NativeError(msg)
        for key in ("pid", "parent_pid", "uid"):
            number_value = role.get(key)
            maximum = MAX_USER_ID if key == "uid" else MAX_PROCESS_ID
            minimum = 1 if key == "pid" else 0
            if type(number_value) is not int or not minimum <= number_value <= maximum:
                msg = "Invalid startup process identity"
                raise NativeError(msg)


def startup_observation(value: object) -> dict[str, object]:
    """Validate the entire privacy-safe startup schema before host persistence.

    Diagnostic process roles and log findings are observations, never authority
    for input or teardown. Unknown and proven-absent containers remain distinct.
    No dynamic text or unrecognized fields may cross this boundary.
    """
    observed = record(value)
    presence = observed.get("container")
    if presence in ("absent", "unknown") and set(observed) == {"container"}:
        return observed
    if presence != "present" or set(observed) != {
        "container",
        "state",
        "logs",
        "processes",
    }:
        msg = "Invalid startup observation"
        raise NativeError(msg)
    _startup_state(record(observed["state"]))
    logs, processes = record(observed["logs"]), record(observed["processes"])
    if set(logs) != {"status", "failure_codes"} or set(processes) != {
        "status",
        "roles",
    }:
        msg = "Invalid startup evidence fields"
        raise NativeError(msg)
    for source in (logs, processes):
        if source.get("status") not in ("complete", "truncated", "unavailable"):
            msg = "Invalid startup evidence availability"
            raise NativeError(msg)
    codes = sequence(logs["failure_codes"])
    if (
        len(codes) > len(STARTUP_FAILURES)
        or any(
            not isinstance(code, str) or code not in STARTUP_FAILURES.values()
            for code in codes
        )
        or len(set(codes)) != len(codes)
        or (logs["status"] == "unavailable" and codes)
    ):
        msg = "Invalid startup failure categories"
        raise NativeError(msg)
    _startup_roles(processes)
    return observed


def _startup_role(
    arguments: list[str], scripts: dict[str, str], executables: dict[str, str]
) -> str | None:
    """Classify only approved executable or exact installed script roles."""
    executable = Path(arguments[0]).name
    role = executables.get(executable)
    if re.fullmatch(r"python(?:3(?:\.(?:12|14))?)?", executable) and len(arguments) > 1:
        role = scripts.get(arguments[1])
        if len(arguments) > SCRIPT_ACTION_INDEX:
            if arguments[1] == "/opt/gow-full-x86/runtime.py" and arguments[2] in (
                "entrypoint",
                "session",
                "hotkeys",
                "frontend",
                "native-client",
            ):
                role = "runtime-" + arguments[2]
            elif arguments[1:3] == [
                "/opt/gow-full-x86/native_diagnostics.py",
                "frontend",
            ]:
                role = "frontend-observer"
    return role


def startup_processes(output: bytes, status: str) -> dict[str, object]:
    """Select only numeric identities and known roles from bounded Docker top."""
    unavailable: dict[str, object] = {"status": "unavailable", "roles": []}
    if status == "unavailable":
        return unavailable
    lines = output.decode("utf-8", errors="replace").splitlines()
    if not lines or lines[0].split() != ["PID", "PPID", "UID", "COMMAND"]:
        return unavailable
    scripts = {
        "/opt/gow-full-x86/startup.py": "supervisor",
        "/opt/gow-full-x86/input_worker.py": "input-worker",
        "/opt/gow-full-x86/transport_probe.py": "receiver-probe",
        "/opt/gow-full-x86/emulator_probe.py": "emulator-probe",
        "/opt/gow-full-x86/stock_hotkeys.py": "stock-hotkeys",
        "/opt/gow-full-x86/native_frontend.py": "frontend-observer",
        "/usr/bin/emulatorlauncher": "stock-launcher",
        "/usr/bin/batocera-launch": "stock-launcher",
    }
    executables = {
        "Xwayland": "xwayland",
        "dbus-daemon": "session-bus",
        "openbox": "window-manager",
        "labwc": "window-manager",
        "udevd": "stock-udev",
        "emulationstation": "emulationstation",
        "emulatorlauncher": "stock-launcher",
        "batocera-launch": "stock-launcher",
        "retroarch": "retroarch",
        "duckstation-qt": "duckstation-qt",
        "xemu": "xemu",
    }
    roles: list[object] = []
    for line in lines[1 : STARTUP_PROCESS_LIMIT + 1]:
        fields = line.split(None, 3)
        if len(fields) != PROCESS_TABLE_COLUMNS or any(
            re.fullmatch(r"[0-9]+", field) is None for field in fields[:3]
        ):
            return unavailable
        arguments = fields[3].split()
        if not arguments:
            return unavailable
        role = _startup_role(
            arguments=arguments, scripts=scripts, executables=executables
        )
        if role is not None:
            roles.append(
                {
                    "role": role,
                    "pid": int(fields[0]),
                    "parent_pid": int(fields[1]),
                    "uid": int(fields[2]),
                }
            )
    return {
        "status": "truncated"
        if status == "truncated" or len(lines) > STARTUP_PROCESS_LIMIT + 1
        else "complete",
        "roles": roles,
    }


def _read_startup_pipe(
    context: ObservationContext, child: subprocess.Popen[bytes], max_lines: int
) -> tuple[bytes, str]:
    """Read one live pipe with finite byte, line and operation time bounds."""
    if child.stdout is None:
        msg = "Startup observation pipe unavailable"
        raise NativeError(msg)
    descriptor = child.stdout.fileno()
    os.set_blocking(descriptor, False)
    output = bytearray()
    line_count = 0
    while True:
        if not select.select([descriptor], [], [], context.remaining())[0]:
            return b"", "unavailable"
        data = os.read(descriptor, min(4096, STARTUP_OUTPUT_BYTES + 1 - len(output)))
        if not data:
            break
        output.extend(data)
        line_count += data.count(b"\n")
        if line_count > max_lines:
            return (
                b"".join(output.splitlines(keepends=True)[:max_lines]),
                "truncated",
            )
        if len(output) > STARTUP_OUTPUT_BYTES:
            return bytes(output[:STARTUP_OUTPUT_BYTES]), "truncated"
    if child.wait(timeout=context.remaining()):
        return b"", "unavailable"
    return bytes(output), "complete"


def bounded_startup_output(
    context: ObservationContext, *args: str, max_lines: int = 64
) -> tuple[bytes, str]:
    """Read bounded bytes/lines without persisting raw logs or process args."""
    child = None
    try:
        context.remaining()
        child = subprocess.Popen(  # noqa: S603 - maintained read-only Docker argv; never a shell.
            ["docker", *args],  # noqa: S607 - installed target Docker binary.
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        return _read_startup_pipe(context=context, child=child, max_lines=max_lines)
    except (NativeError, OSError, subprocess.SubprocessError):
        return b"", "unavailable"
    finally:
        if child is not None:
            if child.poll() is None:
                child.kill()
            # Independent bounded reaping also runs after the observation's
            # own deadline. No helper child may inherit an unbounded wait.
            child.wait(timeout=1)
            if child.stdout is not None:
                child.stdout.close()


def observe_startup(context: ObservationContext) -> dict[str, object]:
    """Attribute missing startup only to revalidated owned-container evidence."""
    try:
        container = context.owned_container(allow_absent=True)
    except (NativeError, OSError, ValueError):
        return {"container": "unknown"}
    if not container:
        return {"container": "absent"}
    state = record(container.get("State"))
    state_observation = {
        key: state.get(source)
        for key, source in (
            ("running", "Running"),
            ("paused", "Paused"),
            ("restarting", "Restarting"),
            ("dead", "Dead"),
            ("oom_killed", "OOMKilled"),
            ("exit_code", "ExitCode"),
            ("pid", "Pid"),
        )
    }
    identifier = text(container.get("Id"))
    raw_logs, log_status = bounded_startup_output(
        context, "logs", "--tail", "64", identifier
    )
    # Only complete exact lines qualify. A truncated final line cannot
    # fabricate a fatal message by losing its private suffix.
    lines = raw_logs.splitlines()
    if raw_logs and not raw_logs.endswith((b"\n", b"\r")):
        lines = lines[:-1]
    codes = sorted(
        {
            STARTUP_FAILURES[line]
            for raw_line in lines[:64]
            if (line := raw_line.decode("utf-8", errors="replace")) in STARTUP_FAILURES
        }
    )
    raw_processes, process_status = bounded_startup_output(
        context, "top", identifier, "-eo", "pid,ppid,uid,args", max_lines=65
    )
    return startup_observation(
        {
            "container": "present",
            "state": state_observation,
            "logs": {"status": log_status, "failure_codes": codes},
            "processes": startup_processes(raw_processes, process_status),
        }
    )
