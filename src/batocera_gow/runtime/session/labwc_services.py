"""Prepare confined stock service identities and private runtime directories."""

import errno
import os
from collections.abc import Mapping, Sequence
from contextlib import ExitStack, suppress
from pathlib import Path


def reject_raw_input_access(path: Path = Path("/dev/uinput")) -> None:
    """Check the actual dropped application cannot open the raw UInput node."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM):
            return
        raise
    else:
        os.close(descriptor)
        message = "Unprivileged native application unexpectedly has raw UInput access"
        raise RuntimeError(message)


def privilege_command(
    *,
    executable: str,
    uid: int,
    gid: int,
    groups: Sequence[int],
    command: Sequence[str],
) -> list[str]:
    """Select the exact unprivileged app account without retaining capabilities."""
    if uid <= 0 or gid <= 0 or 0 in groups:
        message = "Native application identity and groups must be unprivileged"
        raise ValueError(message)
    return [
        executable,
        "--reuid",
        str(uid),
        "--regid",
        str(gid),
        "--groups",
        ",".join(map(str, sorted(set(groups) | {gid}))),
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--bounding-set=-all",
        "--no-new-privs",
        "--",
        *command,
    ]


def stock_privilege_invocation(
    *,
    privilege_prefix: Sequence[str],
    command: Sequence[str],
    env: Mapping[str, str],
) -> tuple[list[str], dict[str, str]]:
    """Restore stock loader values only after the Nix utility drops privilege."""
    utility_env = dict(env)
    assignments = [
        name + "=" + utility_env.pop(name)
        for name in ("LD_PRELOAD", "LD_LIBRARY_PATH")
        if name in utility_env
    ]
    argv = list(privilege_prefix)
    if assignments:
        argv.extend(("/usr/bin/env", "--"))
        argv.extend(assignments)
    argv.extend(command)
    return argv, utility_env


def system_bus_configuration(path: Path, uid: int) -> str:
    """Permit stock context changes without root or direct shortcut injection.

    The service uses the app UID after creating its nondumpable retained UIFD.
    This private bus exposes neither a host bus nor root command execution.
    """
    return (
        "<busconfig><type>system</type><listen>unix:path="
        + str(path)
        + "</listen><auth>EXTERNAL</auth>"
        '<policy context="default"><allow user="root"/><allow user="' + str(uid) + '"/>'
        '<deny own="*"/><deny send_destination="*"/><deny receive_sender="*"/></policy>'
        '<policy user="root"><allow send_destination="org.freedesktop.DBus"/>'
        '<allow receive_sender="*"/>'
        '<allow send_type="method_return" send_requested_reply="true"/>'
        '<allow send_type="error" send_requested_reply="true"/></policy>'
        "<include>/usr/share/dbus-1/system.d/hotkeygen.conf</include>"
        '<policy user="' + str(uid) + '"><allow own="org.batocera.Hotkeygen"/>'
        '<allow send_destination="org.freedesktop.DBus"/><allow receive_sender="*"/>'
        '<allow send_type="method_return" send_requested_reply="true"/>'
        '<allow send_type="error" send_requested_reply="true"/></policy>'
        '<policy user="'
        + str(uid)
        + '"><allow send_destination="org.freedesktop.DBus"/>'
        '<allow receive_sender="org.freedesktop.DBus"/>'
        '<allow send_destination="org.batocera.Hotkeygen" '
        'send_interface="org.batocera.Hotkeygen" '
        'send_path="/" send_member="SetContext" send_type="method_call"/>'
        '<allow send_destination="org.batocera.Hotkeygen" '
        'send_interface="org.batocera.Hotkeygen" '
        'send_path="/" send_member="SetDefaultContext" send_type="method_call"/>'
        '<allow receive_type="method_return" receive_requested_reply="true"/>'
        '<allow receive_type="error" receive_requested_reply="true"/>'
        "</policy></busconfig>"
    )


def prepare_private_udev_directory(directory: Path) -> None:
    """Require owned root-controlled data and no existing service endpoint."""
    directory.mkdir(mode=0o755, exist_ok=True)
    with ExitStack() as resources:
        descriptor = os.open(
            directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        resources.callback(os.close, descriptor)
        info = os.fstat(descriptor)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = "Private udev directory is not root-controlled"
            raise RuntimeError(message)
        try:
            os.stat("control", dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            message = "Refusing an existing udev control endpoint"
            raise RuntimeError(message)
        with suppress(FileExistsError):
            os.mkdir(path="data", mode=0o755, dir_fd=descriptor)
        data = os.open(
            "data",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=descriptor,
        )
        resources.callback(os.close, data)
        info = os.fstat(data)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = "Private udev data is not root-controlled"
            raise RuntimeError(message)
