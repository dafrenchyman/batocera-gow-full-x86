"""Run one fresh stock evmapy generation entirely as the application account.

The only constructor adaptation is a temporary, one-attempt UInput callable.
Neither stock event processing nor commands ever retain the directory grant.
"""

import argparse
import contextlib
import ctypes
import importlib
import os
import select
import signal
import socket
import stat
import threading
from typing import cast

from batocera_gow.runtime.input.confinement import (
    attest_service_confinement,
    confine_service,
)
from batocera_gow.runtime.input.process_pins import LIBC

from . import prepared
from .descriptors import STDERR_FILENO, descriptors, identity, seal_creation_grant
from .lifecycle import StockLifecycle
from .protocol import drain_target, receive, send


def _arm_parent(parent: int) -> None:
    if LIBC.prctl(1, signal.SIGTERM, 0, 0, 0) or os.getppid() != parent:
        raise OSError(ctypes.get_errno(), "Shortcut parent lifetime changed")


def run_child(  # noqa: C901, PLR0912, PLR0915 - one ordered confinement/construction/authorization/teardown protocol.
    *, channel: socket.socket, directory: int, uid: int, gid: int, groups: list[int]
) -> None:
    """Confine before imports/construction, attest, await authorization and run.

    Handled parent EOF/TERM neutralizes before closing. Fatal namespace death
    cannot promise Python cleanup or an observed neutral event.
    """
    if uid <= 0 or gid <= 0 or 0 in groups:
        message = "Shortcut child requires a non-root application identity"
        raise ValueError(message)
    parent = os.getppid()

    def terminate(number: int, frame: object) -> None:
        del number, frame
        message = "Shortcut child lifetime ended"
        raise InterruptedError(message)

    previous = signal.signal(signal.SIGTERM, terminate)
    lifecycle: StockLifecycle | None = None
    grant: tuple[int, int, int] | None = None
    baseline = descriptors()
    stopping = threading.Event()
    watcher: threading.Thread | None = None
    completion_token: int | None = None
    try:
        _arm_parent(parent)
        confine_service(uid=uid, gid=gid, groups=groups)
        _arm_parent(parent)  # setuid clears the kernel's parent-death signal.
        attest_service_confinement(uid=uid, gid=gid, groups=groups)
        grant_info = os.stat("uinput", dir_fd=directory, follow_symlinks=False)
        grant = identity(grant_info)
        if (
            not stat.S_ISCHR(grant_info.st_mode)
            or grant_info.st_rdev != os.makedev(10, 223)
            or grant_info.st_uid != uid
            or grant_info.st_nlink != 1
        ):
            message = "Invalid private shortcut UInput grant"
            raise RuntimeError(message)
        socket_path = prepared.CONFIGURATION / "evmapy.socket"
        if socket_path.exists() or socket_path.is_symlink():
            message = "Refusing preexisting stock shortcut control socket"
            raise RuntimeError(message)
        configuration = prepared.snapshot_prepared()
        send(channel, {"phase": "constructing"})
        # Stock imports must not precede permanent confinement.
        evdev = importlib.import_module("evdev")
        stock = importlib.import_module("evmapy.multiplexer")
        lifecycle = StockLifecycle(
            channel=channel, directory=directory, evdev=evdev, stock=stock
        )
        lifecycle.construct()
        seal_creation_grant(directory, grant)
        directory = -1
        receipt = lifecycle.receipt(grant)
        if prepared.snapshot_prepared() != configuration:
            message = "Stock prepared configuration mutated during construction"
            raise RuntimeError(message)
        receipt.update(
            phase="constructed",
            credentials=attest_service_confinement(uid=uid, gid=gid, groups=groups),
            grant_absent=True,
            all_cloexec=True,
            configuration=configuration,
        )
        send(channel, receipt)
        if receive(channel) != {"command": "run"}:
            message = "Expected shortcut run authorization"
            raise ValueError(message)
        mux = lifecycle.mux
        if mux is None:
            message = "Missing constructed stock multiplexer"
            raise RuntimeError(message)
        ended: object = stock.SIGTERMReceivedException
        if not isinstance(ended, type) or not issubclass(ended, Exception):
            message = "Missing stock termination exception"
            raise TypeError(message)

        def watch_parent() -> None:
            nonlocal completion_token
            try:
                while not stopping.is_set():
                    if not select.select([channel], [], [], 0.05)[0]:
                        continue
                    request = receive(channel)
                    if request.get("command") != "stop":
                        message = "Unexpected shortcut parent command"
                        raise ValueError(message)  # noqa: TRY301 - invalid parent commands share the disconnect cancellation path.
                    token = request.get("token")
                    if token is not None:
                        if type(token) is not int or not 0 < token < 2**31:
                            message = "Invalid shortcut completion token"
                            raise ValueError(message)  # noqa: TRY301 - invalid tokens share the disconnect cancellation path.
                        completion_token = token
                    break
            except (EOFError, OSError, ValueError):
                pass
            finally:
                if not stopping.is_set():
                    os.kill(os.getpid(), signal.SIGTERM)

        watcher = threading.Thread(
            target=watch_parent, name="shortcut-parent", daemon=True
        )
        watcher.start()
        send(channel, {"phase": "running"})
        with contextlib.suppress(ended):
            # The unchanged loop is private; public run closes the target too early.
            mux._run()  # noqa: SLF001  # pyright: ignore[reportPrivateUsage]
    except InterruptedError:
        pass
    finally:
        # Prevent a second handled TERM from interrupting release/close.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        stopping.set()
        if watcher is not None:
            # Stop the watcher before reusing the same owned channel for ACK.
            watcher.join(timeout=1)
        try:
            try:
                if directory >= 0 and grant is not None:
                    seal_creation_grant(directory, grant)
            finally:
                if lifecycle is not None:
                    token = completion_token
                    lifecycle.close(
                        drain=(
                            lambda target: drain_target(
                                channel=channel, target=target, token=token
                            )
                        )
                        if token is not None
                        else None
                    )
        finally:
            for number in descriptors() - baseline:
                if number > STDERR_FILENO:
                    os.close(number)
            signal.signal(signal.SIGTERM, previous)
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
        send(channel, {"phase": "stopped"})


class Arguments(argparse.Namespace):
    """Fixed child descriptor and numeric identity arguments."""

    values: list[str]  # pyright: ignore[reportUninitializedInstanceVariable]


def main() -> None:
    """Run only the fixed generation child or confined owned clear operation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("values", nargs="+")
    args = Arguments()
    parser.parse_args(namespace=args)
    clear = args.values[0] == "clear"
    values = args.values[1:] if clear else args.values
    if len(values) != (4 if clear else 5):
        parser.error("expected channelFD [directoryFD] uid gid commaGroups")
    channel_fd = int(values[0])
    offset = 1 if clear else 2
    uid, gid = int(values[offset]), int(values[offset + 1])
    groups = [int(value) for value in values[offset + 2].split(",") if value]
    with socket.socket(fileno=channel_fd) as channel:
        if clear:
            if uid <= 0 or gid <= 0 or 0 in groups:
                message = "Clear requires a non-root application identity"
                raise ValueError(message)
            confine_service(uid=uid, gid=gid, groups=groups)
            attest_service_confinement(uid=uid, gid=gid, groups=groups)
            request = receive(channel)
            records = request.get("configuration")
            if (
                set(request) != {"command", "configuration"}
                or request.get("command") != "clear"
                or not isinstance(records, list)
            ):
                message = "Invalid owned clear request"
                raise ValueError(message)
            prepared.clear_prepared(cast("list[object]", records))
            send(channel, {"phase": "cleared"})
        else:
            run_child(
                channel=channel,
                directory=int(values[1]),
                uid=uid,
                gid=gid,
                groups=groups,
            )


if __name__ == "__main__":
    main()
