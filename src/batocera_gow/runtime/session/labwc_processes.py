"""Admit and settle the exact owned LabWC compositor and native primary child."""

import os
import shlex
import socket
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import TextIO

from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.session.labwc_environment import prepare_parent_pointer
from batocera_gow.runtime.session.labwc_rules import prepare_config
from batocera_gow.runtime.session.labwc_services import (
    privilege_command,
    stock_privilege_invocation,
)
from batocera_gow.runtime.session.process import ProcessSupervisor

DISPLAY_SHUTDOWN_GRACE = 6


def wait_for_compositor_exit(
    compositor: subprocess.Popen[bytes],
    log: TextIO,
    *,
    observe_clean_exit: bool = False,
) -> int:
    """Report bounded owned output without changing the original status."""
    status = compositor.wait()
    if type(status) is not int:
        message = "Owned compositor exit status is not an actual integer"
        raise RuntimeError(message)
    if not status and not observe_clean_exit:
        return status
    # Parent fixtures drain stderr after exit. Keep the extra clean-exit
    # sample small; ordinary nonzero failure reporting keeps its old bound.
    limit = 4096 if not status else 16384
    try:
        tail = os.pread(
            log.fileno(), limit, max(0, os.fstat(log.fileno()).st_size - limit)
        )
    except OSError as error:
        sys.stderr.write(f"Cannot read owned LabWC failure log: {error}\n")
    else:
        if tail or observe_clean_exit:
            sys.stderr.write(
                f"LabWC exited with status {status}; owned log tail:\n"
                + tail.decode("utf-8", errors="replace")
                + "\n"
            )
    return status


def _primary_arguments(command: Sequence[str]) -> list[bytes]:
    return [
        os.fsencode(sys.executable),
        os.fsencode(RUNTIME_ROOT / "runtime.py"),
        b"native-client",
        *(os.fsencode(argument) for argument in command),
    ]


def _primary_admitted(
    primary: OwnedProcess, *, command: Sequence[str], uid: int
) -> bool:
    """Validate the exact direct-child role once, before retaining its process pin."""
    if not primary.valid():
        return False
    root = Path(f"/proc/{primary.pid}")
    try:
        valid = (
            primary.valid()
            and root.stat().st_uid == uid
            and root.joinpath("cmdline").read_bytes().split(b"\0")[:-1]
            == _primary_arguments(command)
            and root.joinpath("exe").samefile(sys.executable)
            and primary.valid()
        )
    except (FileNotFoundError, ProcessLookupError):
        if not primary.valid():
            return False
        raise
    if not valid:
        if not primary.valid():
            return False
        message = "Owned LabWC primary client identity changed"
        raise RuntimeError(message)
    return True


def pin_primary(
    compositor: OwnedProcess, *, command: Sequence[str], uid: int
) -> OwnedProcess | None:
    """Pin only the actual direct native-client child, never an application child."""
    children = Path(f"/proc/{compositor.pid}/task/{compositor.pid}/children")
    try:
        identifiers = children.read_text(encoding="ascii").split()
    except FileNotFoundError:
        return None
    for identifier in identifiers:
        try:
            root = Path(f"/proc/{identifier}")
            if root.joinpath("cmdline").read_bytes().split(b"\0")[:-1] != (
                _primary_arguments(command)
            ):
                continue
            primary = OwnedProcess(int(identifier), compositor)
        except (FileNotFoundError, ProcessLookupError):
            continue
        try:
            if _primary_admitted(primary, command=command, uid=uid):
                return primary
        except BaseException:
            primary.close()
            raise
        primary.close()
    return None


def owned_compositor_live(
    compositor: subprocess.Popen[bytes],
    pin: OwnedProcess,
) -> bool:
    """Check the pinned compositor and distinguish completed exit from identity loss.

    Return false only when the original child supplies an exit status. Raise
    RuntimeError if the pin no longer matches and the child has not exited.
    """
    if compositor.pid != pin.pid:
        message = "Owned compositor identity changed"
        raise RuntimeError(message)
    if pin.valid():
        return True
    status = compositor.poll()
    if type(status) is int:
        # A normal primary client can end between the loop poll and this guard.
        # The owned child still supplies its real zero, nonzero or signal status.
        return False
    message = "Owned compositor identity changed"
    raise RuntimeError(message)


def settle_compositor(
    compositor: subprocess.Popen[bytes], pin: OwnedProcess
) -> int | None:
    """Use the existing owned shutdown bound, then collect actual terminal status."""
    try:
        return compositor.wait(timeout=DISPLAY_SHUTDOWN_GRACE)
    except subprocess.TimeoutExpired:
        # A timeout boundary is not an atomic scheduling cutoff.
        if not owned_compositor_live(compositor, pin):
            return compositor.poll()
        return None


def start_display(  # noqa: PLR0913 - fixed app identity, borrowed parent connection and existing cleanup stack.
    supervisor: ProcessSupervisor,
    *,
    command: Sequence[str],
    env: Mapping[str, str],
    app: Mapping[str, str],
    uid: int,
    gid: int,
    groups: Sequence[int],
    parent: socket.socket,
    runtime: Path,
    resources: ExitStack,
) -> tuple[subprocess.Popen[bytes], OwnedProcess, TextIO]:
    """Start the compositor through the borrowed session and cleanup stack."""
    config = prepare_config(
        runtime=runtime,
        uid=uid,
        gid=gid,
        home=Path("/home/retro"),
        stock_rules=Path("/usr/share/labwc/rc.xml"),
        transport_mode=env.get("GOW_NATIVE_TRANSPORT"),
    )
    display_env = dict(
        app,
        WAYLAND_SOCKET=str(parent.fileno()),
        WLR_BACKENDS="wayland,libinput",
        WLR_WL_OUTPUTS="1",
        WLR_RENDERER="gles2",
        WLR_XWAYLAND="/usr/bin/Xwayland",
        LIBSEAT_BACKEND="builtin",
        SEATD_VTBOUND="0",
        LABWC_UPDATE_ACTIVATION_ENV="",
    )
    client = [
        sys.executable,
        str(RUNTIME_ROOT / "runtime.py"),
        "native-client",
        *command,
    ]
    log = resources.enter_context((runtime / "labwc.log").open("w+", encoding="utf-8"))
    compositor_command, compositor_env = stock_privilege_invocation(
        privilege_prefix=privilege_command(
            executable=env["GOW_SETPRIV"],
            uid=uid,
            gid=gid,
            groups=groups,
            command=[],
        ),
        command=[
            "/usr/bin/labwc",
            "-d",
            "-C",
            str(config),
            "-S",
            shlex.join(client),
        ],
        env=prepare_parent_pointer(env=display_env),
    )
    compositor = supervisor.spawn(
        compositor_command,
        compositor_env,
        stdout=log,
        stderr=subprocess.STDOUT,
        pass_fds=(parent.fileno(),),
    )
    compositor_pin = OwnedProcess(compositor.pid)
    resources.callback(compositor_pin.close)
    return compositor, compositor_pin, log
