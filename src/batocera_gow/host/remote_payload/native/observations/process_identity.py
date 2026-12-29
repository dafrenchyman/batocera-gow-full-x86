"""Bounded native process identity observation."""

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
from batocera_gow.runtime.integration_cases import (
    get_case,
    native_session_command,
)
from batocera_gow.runtime.selection import ImageSelection

MAX_INIT_COMMAND_BYTES = 4096


_RAW_TRANSPORT_INIT_COMMAND = [
    "/usr/bin/python3",
    "/opt/gow-full-x86/transport_probe.py",
]


_RAW_NATIVE_INIT_COMMANDS = (
    ["/opt/gow-full-x86/frontend.sh"],
    _RAW_TRANSPORT_INIT_COMMAND,
    ["/usr/bin/python3", "/opt/gow-full-x86/emulator_probe.py"],
)


PROC_START_FIELD = 19


def _admit_native_init_command(
    context: ObservationContext, command: object, selection: ImageSelection
) -> None:
    """Join Docker CMD to the owned leaf, or admit an existing raw caller."""
    identifier = context.request.get("canonical_id")
    legacy = selection.display_backend == "xwayland-openbox"
    msg = "Native owned container init binding failed"
    if "canonical_id" not in context.request:
        approved = (
            (_RAW_TRANSPORT_INIT_COMMAND,) if legacy else _RAW_NATIVE_INIT_COMMANDS
        )
        if command not in approved:
            raise NativeError(msg)
        return
    if not isinstance(identifier, str):
        raise NativeError(msg)
    try:
        definition = get_case(identifier)
    except ValueError as error:
        raise NativeError(msg) from error
    transport = definition.probe in ("receivers", "transport")
    transport_required = legacy or context.request.get("transport_diagnostic") is True
    keyboard = definition.probe == "frontend" and definition.frontend_scope == "full"
    if (
        definition.adapter != "session"
        or not definition.applicable(selection)
        or (transport_required and not transport)
        or (context.request.get("keyboard_diagnostic") is True and not keyboard)
        or command != native_session_command(definition.id)
    ):
        raise NativeError(msg)


def native_init_snapshot(
    context: ObservationContext, container: dict[str, object]
) -> dict[str, int]:
    """Recheck immutable source/startup/private namespace and real init files."""
    image = context.verified_image()
    selection = ImageSelection.from_record(context.request)
    entrypoint = record(image.get("Config")).get("Entrypoint")
    config, host, state = (
        record(container.get("Config")),
        record(container.get("HostConfig")),
        record(container.get("State")),
    )
    command = config.get("Cmd")
    pid = state.get("Pid")
    legacy = selection.display_backend == "xwayland-openbox"
    if (
        config.get("Entrypoint") != entrypoint
        or host.get("Privileged") is not False
        or host.get("PidMode") not in ("", "private")
        or state.get("Running") is not True
        or type(pid) is not int
        or pid <= 1
    ):
        msg = "Native owned container init binding failed"
        raise NativeError(msg)
    _admit_native_init_command(context=context, command=command, selection=selection)
    prefix = (
        [text(item).encode() for item in sequence(entrypoint)[1:]]
        if legacy
        else [b"/opt/gow-full-x86/runtime.py", b"entrypoint"]
    )
    process = Path("/proc") / str(pid)
    with (process / "cmdline").open("rb") as stream:
        arguments = stream.read(MAX_INIT_COMMAND_BYTES + 1)
    stat_value = (process / "stat").read_text(encoding="utf-8")
    try:
        fields = stat_value[stat_value.rindex(")") + 2 :].split()
        start = int(fields[PROC_START_FIELD])
        valid = fields[0] not in ("Z", "X", "x") and start > 0
    except (IndexError, ValueError):
        valid, start = False, 0
    if (
        not valid
        or len(arguments) > MAX_INIT_COMMAND_BYTES
        or arguments.split(b"\0")[1:]
        != [
            *prefix,
            *[text(item).encode() for item in sequence(command)],
            b"",
        ]
    ):
        msg = "Native owned container init binding failed"
        raise NativeError(msg)
    namespace, executable = (process / "ns/pid").stat(), (process / "exe").stat()
    return {
        "start_time_ticks": start,
        "pid_namespace_device": namespace.st_dev,
        "pid_namespace_inode": namespace.st_ino,
        "executable_device": executable.st_dev,
        "executable_inode": executable.st_ino,
    }
