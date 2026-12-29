"""Device-free original checkpoint admission and exact isolation policy contract."""

import json
import os

from batocera_gow.common.files import open_directory, read_at
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.state import OwnedState

_SYSTEM_MEMORY_BYTES = 4 * 1024**3
_SYSTEM_NANO_CPUS = 2_000_000_000
_SYSTEM_PROCESS_LIMIT = 512


def validate_policy(
    *,
    context: TargetContext,
    state: OwnedState,
    container: dict[str, object],
    expected: dict[str, object],
) -> None:
    """Require full isolation at creation, startup and active observation."""
    configuration = record(container.get("Config"))
    development = context.development_bindings()
    observed_development = [
        record(value)
        for value in sequence(container.get("Mounts"))
        if str(record(value).get("Destination", "")).startswith("/opt/gow-full-x86")
    ]
    if len(observed_development) != len(development) or any(
        not any(
            value.get("Source") == mount["source"]
            and value.get("Destination") == mount["destination"]
            and value.get("Type") == "bind"
            and value.get("RW") is False
            for value in observed_development
        )
        for mount in development
    ):
        message = "Actual system development mounts differ from snapshot"
        raise NativeError(message)
    host = record(container.get("HostConfig"))
    home = [
        record(value)
        for value in sequence(container.get("Mounts"))
        if record(value).get("Destination") == "/home/retro"
    ]
    command = [
        "/opt/gow-full-x86/integration.py",
        "run",
        expected["case_id"],
        "--manifest-version",
        "1",
    ]
    if (
        configuration.get("Entrypoint") != ["/usr/bin/python3"]
        or configuration.get("Cmd") != command
        or configuration.get("WorkingDir") != "/opt/gow-full-x86"
        or configuration.get("User") not in ("", "0", "root")
        or len(home) != 1
        or home[0].get("Type") != "bind"
        or home[0].get("Source") != str(state.path)
        or home[0].get("RW") is not True
        or host.get("NetworkMode") != "none"
        or host.get("Privileged") is not False
        or host.get("PidMode") not in ("", None)
        or host.get("IpcMode") != "private"
        or host.get("Devices") not in (None, [])
        or sorted(text(value) for value in sequence(host.get("CapAdd")))
        != ["CHOWN", "DAC_OVERRIDE", "FOWNER", "KILL", "SETGID", "SETUID"]
        or host.get("SecurityOpt")
        not in (["no-new-privileges"], ["no-new-privileges:true"])
        or host.get("RestartPolicy") != {"Name": "no", "MaximumRetryCount": 0}
        or record(host.get("LogConfig")).get("Type") != "json-file"
        or record(record(host.get("LogConfig")).get("Config"))
        != {"max-size": "64k", "max-file": "2"}
        or record(host.get("Tmpfs"))
        != {
            "/tmp": "rw,exec,nosuid,nodev,size=32m",  # noqa: S108 - bounded private in-container tmpfs, not a host temporary file.
            "/run": "rw,exec,nosuid,nodev,size=32m",
        }
        or any(
            record(value).get("Type") != "tmpfs"
            and record(value).get("Destination") != "/home/retro"
            and not any(
                record(value).get("Destination") == mount["destination"]
                for mount in development
            )
            for value in sequence(container.get("Mounts"))
        )
        or host.get("CapDrop") != ["ALL"]
        or host.get("Memory") != _SYSTEM_MEMORY_BYTES
        or host.get("MemorySwap") != _SYSTEM_MEMORY_BYTES
        or host.get("NanoCpus") != _SYSTEM_NANO_CPUS
        or host.get("PidsLimit") != _SYSTEM_PROCESS_LIMIT
    ):
        message = "System container lower-level isolation policy differs"
        raise NativeError(message)
    policy = read_checkpoint(state, "system-policy.json")
    if policy is None:
        message = "Original system execution policy unavailable"
        raise NativeError(message)
    required = {
        "PUID": str(state.uid),
        "PGID": str(state.gid),
        "GOW_DEBUG": policy.get("GOW_DEBUG"),
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
        "GOW_INTEGRATION_MODE": text(context.request.get("execution_mode", "packaged")),
        **(
            {
                "GOW_DEVELOPMENT_SNAPSHOT": text(
                    context.request.get("development_snapshot")
                )
            }
            if development
            else {}
        ),
    }
    if policy != required or policy.get("GOW_DEBUG") not in ("0", "1"):
        message = "Original system execution policy differs"
        raise NativeError(message)
    environment = sequence(configuration.get("Env"))
    for key, value in policy.items():
        if [item for item in environment if str(item).startswith(key + "=")] != [
            key + "=" + text(value)
        ]:
            message = "System container application environment policy differs"
            raise NativeError(message)


def create_arguments(
    *,
    state: OwnedState,
    request: dict[str, object],
    expected: dict[str, object],
    debug: object,
    development_arguments: list[str],
) -> list[str]:
    """Return the fixed isolated Docker create command for the admitted case."""
    return [
        "create",
        "--pull",
        "never",
        "--name",
        text(expected["name"]),
        "--label",
        "io.gow.integration.owner=" + state.token,
        "--label",
        "io.gow.integration.run=" + state.run_id,
        "--label",
        "io.gow.integration.case=" + text(expected["case_id"]),
        "--user",
        "0",
        "--network",
        "none",
        "--ipc",
        "private",
        "--workdir",
        "/opt/gow-full-x86",
        "--cap-drop",
        "ALL",
        "--cap-add",
        "CHOWN",
        "--cap-add",
        "DAC_OVERRIDE",
        "--cap-add",
        "FOWNER",
        "--cap-add",
        "SETUID",
        "--cap-add",
        "SETGID",
        # PID1 must signal/reap its owned children after dropping their UID.
        "--cap-add",
        "KILL",
        "--security-opt",
        "no-new-privileges",
        "--memory",
        "4294967296",
        "--memory-swap",
        "4294967296",
        "--cpus",
        "2",
        "--pids-limit",
        "512",
        "--log-driver",
        "json-file",
        "--log-opt",
        "max-size=64k",
        "--log-opt",
        "max-file=2",
        "--tmpfs",
        "/tmp:rw,exec,nosuid,nodev,size=32m",  # noqa: S108 - bounded private in-container tmpfs, not a host temporary file.
        "--tmpfs",
        "/run:rw,exec,nosuid,nodev,size=32m",
        "--mount",
        "type=bind,src=" + str(state.path) + ",dst=/home/retro",
        "--env",
        "PUID=" + str(state.uid),
        "--env",
        "PGID=" + str(state.gid),
        "--env",
        "GOW_DEBUG=" + str(debug),
        "--env",
        "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
        "--env",
        "GOW_INTEGRATION_MODE=" + text(request.get("execution_mode", "packaged")),
        *development_arguments,
        "--entrypoint",
        "/usr/bin/python3",
        text(expected["image"]),
        "/opt/gow-full-x86/integration.py",
        "run",
        text(expected["case_id"]),
        "--manifest-version",
        "1",
    ]


def read_checkpoint(state: OwnedState, name: str) -> dict[str, object] | None:
    """Read only a private original checkpoint under the checked state pin."""
    control = open_directory(state.path / ".native-control")
    try:
        try:
            return record(
                json.loads(
                    read_at(
                        directory=control,
                        name=name,
                        maximum=16384,
                        owner=(os.geteuid(), os.getegid()),
                    )
                )
            )
        except FileNotFoundError:
            return None
    finally:
        os.close(control)
