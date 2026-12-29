"""Own the confined single-cycle KEY_MENU creator and its neutralization."""

import errno
import fcntl
import os
import re
import select
import signal
import socket
import struct
import time
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.confinement import confine_service
from batocera_gow.runtime.input.lease import require_input_lease
from batocera_gow.runtime.input.process_pins import LIBC
from batocera_gow.runtime.input.sources import sysname

from . import protocol


def emit_menu(descriptor: int, *, down: bool) -> None:
    """Write exactly one KEY_MENU edge and SYN, refusing a partial kernel write."""
    payload = protocol.EVENT.pack(0, 0, 1, 139, int(down)) + protocol.EVENT.pack(
        0, 0, 0, 0, 0
    )
    if os.write(descriptor, payload) != len(payload):
        message = "Incomplete fixed keyboard kernel write"
        raise OSError(errno.EIO, message)


def holder_cycle(
    *, connection: socket.socket, creator: int, expires: float, lease: Path
) -> None:
    """Consume one down/up cycle and neutralize held input before returning."""
    stage = 0
    held = False
    try:
        while True:
            if time.monotonic() >= expires:
                message = "Fixed keyboard holder lifetime expired"
                raise InterruptedError(message)
            if not select.select([connection], [], [], 0.2)[0]:
                require_input_lease(lease)
                continue
            request = protocol.receive(connection)
            if set(request) != {"phase"}:
                message = "Invalid fixed holder operation"
                raise DiagnosticError(message)
            phase = request["phase"]
            if phase == "abort":
                if held:
                    emit_menu(creator, down=False)
                    held = False
                protocol.send(connection, {"phase": "neutral"})
                if protocol.receive(connection) != {"phase": "destroy"}:
                    message = "Invalid holder destruction acknowledgement"
                    raise DiagnosticError(message)
                return
            require_input_lease(lease)
            if (
                stage >= len(protocol.HOLDER_EDGES)
                or phase != protocol.HOLDER_EDGES[stage]
            ):
                message = "Holder input cycle already consumed"
                raise DiagnosticError(message)
            held = phase == "down"
            emit_menu(creator, down=held)
            stage += 1
            protocol.send(connection, {"phase": phase})
    finally:
        if held:
            emit_menu(creator, down=False)


def holder_lease(resources: ExitStack) -> Path:
    """Pin the renewable lease's root-controlled directory before confinement."""
    # The app owns its 0750 home. Cap-free UID0 cannot traverse it, so retain
    # only the root-controlled directory, not an obsolete renewable file.
    control = os.open(
        protocol.HOME / ".native-control",
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
    )
    resources.callback(os.close, control)
    info = os.fstat(control)
    if info.st_uid != 0 or info.st_mode & 0o022:
        message = "Keyboard lease directory is not root-controlled"
        raise DiagnosticError(message)
    return Path(f"/proc/self/fd/{control}/lease")


def run_holder(descriptor: int) -> None:
    """Create one fixed KEY_MENU source only after irreversible confinement.

    This role accepts only an inherited socket and a validated run identifier.
    Root owns node/metadata publication. Handled EOF, lease loss and TERM release
    the source. PDEATHSIG is best effort: fatal PID1/SIGKILL is failed acceptance,
    not a guarantee that Python cleanup, ordered REMOVE or neutral proof executes.
    """
    parent = os.getppid()
    with ExitStack() as resources, socket.socket(fileno=descriptor) as connection:
        connection.settimeout(3)
        seed = protocol.receive(connection)
        run_id = seed.get("run_id")
        if (
            set(seed) != {"run_id"}
            or not isinstance(run_id, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id)
        ):
            message = "Invalid fixed holder seed"
            raise DiagnosticError(message)
        if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
            message = "Keyboard holder requires root identity"
            raise DiagnosticError(message)

        # Install the handler before arming PDEATHSIG and close its setup race.
        def terminate(number: int, frame: object) -> None:
            del number, frame
            message = "Keyboard holder parent or lifetime ended"
            raise InterruptedError(message)

        signal.signal(signal.SIGTERM, terminate)
        signal.signal(signal.SIGINT, terminate)
        if LIBC.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
            message = "Keyboard holder parent changed"
            raise DiagnosticError(message)
        lease = holder_lease(resources)
        confine_service(uid=0, gid=0, groups=[])
        if LIBC.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
            message = "Confined keyboard holder parent changed"
            raise DiagnosticError(message)
        expires = time.monotonic() + protocol.MAX_SOURCE_LIFETIME
        creator = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        created = False
        try:
            fcntl.ioctl(creator, 0x40045564, 1)  # UI_SET_EVBIT(EV_KEY)
            fcntl.ioctl(creator, 0x40045565, 139)  # UI_SET_KEYBIT(KEY_MENU)
            name = "gow-key-menu-" + run_id
            setup = struct.pack("HHHH80sI", 3, 0, 0, 1, name.encode(), 0)
            fcntl.ioctl(creator, 0x405C5503, setup)  # UI_DEV_SETUP
            fcntl.ioctl(creator, 0x5501)  # UI_DEV_CREATE
            created = True
            protocol.send(
                connection,
                {
                    "creator_fd": creator,
                    "creator_fd_flags": fcntl.fcntl(creator, fcntl.F_GETFD),
                    "creator_status_flags": fcntl.fcntl(creator, fcntl.F_GETFL),
                    "sysname": sysname(creator),
                    "name": name,
                    "dumpable": int(LIBC.prctl(3, 0, 0, 0, 0)),
                },
            )
            holder_cycle(
                connection=connection, creator=creator, expires=expires, lease=lease
            )
        finally:
            try:
                if created:
                    fcntl.ioctl(creator, 0x5502)  # UI_DEV_DESTROY
            finally:
                os.close(creator)
