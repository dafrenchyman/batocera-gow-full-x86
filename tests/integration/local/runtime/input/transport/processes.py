"""Real owned fixture child startup, stock CLI translation and settlement."""

import json
import os
import select
import shutil
import socket
import subprocess
import sys
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path
from typing import override

import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
from tests.integration.local.runtime.input.transport.kernel import Kernel
from tests.integration.local.runtime.input.transport.legacy_kernel import LegacyKernel
from tests.integration.local.runtime.input.transport.protocol import MODULE


class Processes:
    """Translate only installed stock CLI/helper subprocesses to owned fixtures."""

    DEVNULL = subprocess.DEVNULL
    TimeoutExpired = subprocess.TimeoutExpired
    SubprocessError = subprocess.SubprocessError

    def __init__(self, kernel: Kernel) -> None:
        """Track every actual owned stock helper and diagnostic API child."""
        self.kernel = kernel
        self.children: list[subprocess.Popen[bytes]] = []
        self.api_creator: int | None = None
        self.api_command: tuple[str, ...] = (sys.executable, "-m", MODULE)

    def Popen(  # noqa: N802, PLR0913 - exact external subprocess boundary.
        self,
        args: list[str],
        *,
        env: Mapping[str, str],
        stdin: int,
        stdout: int,
        pass_fds: tuple[int, ...] = (),
        start_new_session: bool = False,
        stderr: int | None = None,
    ) -> subprocess.Popen[bytes]:
        """Retain real child ownership at installed stock executable boundaries."""
        del stderr
        if args == ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]:
            parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            writers = self.kernel.final.writers
            command = [
                *self.api_command,
                "api",
                str(child.fileno()),
                *map(str, writers),
            ]
            process = subprocess.Popen(  # noqa: S603 - fixed owned API fixture module under the current interpreter.
                command,
                env=env,
                pass_fds=(
                    child.fileno(),
                    *writers,
                    *((self.api_creator,) if self.api_creator is not None else ()),
                ),
                stdin=stdin,
                stdout=stdout,
            )
            child.close()
            try:
                parent.settimeout(3)
                if input_shortcut_protocol.packet(parent) != {"written": True}:
                    message = "Stock API fixture did not write its actual events"
                    raise RuntimeError(message)
            finally:
                parent.close()
            self.kernel.final.held = [57]
        else:
            helper = [
                sys.executable,
                "-m",
                "tests.integration.local.runtime.input.worker.executable_fixtures.stock_service",
            ]
            if args[5] == "clear":
                helper.extend([*args[5:], str(self.kernel.directory)])
            else:
                helper.extend(
                    [
                        args[5],
                        args[6],
                        str(self.kernel.directory),
                        str(self.kernel.directory / "outcome"),
                        "parent-transport",
                    ]
                )
            process = subprocess.Popen(  # noqa: S603 - fixed stock fixture helper selected from installed owned test files.
                helper,
                env=env,
                pass_fds=pass_fds,
                stdin=stdin,
                stdout=stdout,
                start_new_session=start_new_session,
            )
            if args[5] != "clear":
                self.kernel.source.process = process
        self.children.append(process)
        return process

    def run(
        self, args: list[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        """Supply stock's observed details over its external CLI boundary."""
        if args[-1] != "details":
            raise ValueError(args)
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=json.dumps(self.kernel.details()).encode(),
            stderr=b"",
        )


class LegacyProcesses(Processes):
    """Model stock43 get_context/send at the existing subprocess boundary."""

    def __init__(self, kernel: LegacyKernel) -> None:
        """Model stock43 command ABI without replacing the production protocol."""
        super().__init__(kernel)
        self.legacy_kernel = kernel

    @override
    def run(
        self, args: list[str], **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        if args[:2] == ["/usr/bin/python3", "-c"]:
            return subprocess.CompletedProcess(
                args=args,
                returncode=0,
                stdout=b'{"name":"emulationstation","keys":{"menu":57}}',
                stderr=b"",
            )
        return super().run(args, **kwargs)

    def Popen(  # noqa: N802, PLR0913 - exact external subprocess boundary.
        self,
        args: list[str],
        *,
        env: Mapping[str, str],
        stdin: int,
        stdout: int,
        pass_fds: tuple[int, ...] = (),
        start_new_session: bool = False,
        stderr: int | None = None,
        **_identity: object,
    ) -> subprocess.Popen[bytes]:
        """Translate only the installed stock send helper to an owned real child."""
        if args != ["/usr/bin/hotkeygen", "--send", "menu", "--send-delay", "5"]:
            return super().Popen(
                args=args,
                env=env,
                stdin=stdin,
                stdout=stdout,
                pass_fds=pass_fds,
                start_new_session=start_new_session,
                stderr=stderr,
            )
        self.api_command = (
            str(Path(sys.executable).resolve()),
            str(self.legacy_kernel.root / "transport_probe.py"),
        )
        kernel = self.legacy_kernel
        if kernel.final.process is None:
            message = "Legacy helper requires the actual final creator"
            raise TypeError(message)
        creator = kernel.real_open(
            kernel.root / "helper.creator", os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600
        )
        kernel.helper.creator = kernel.physical_identity(kernel.real_fstat(creator))
        self.api_creator = creator
        try:
            process = super().Popen(
                args=args,
                env=dict(
                    env,
                    PYTHONPATH=str(kernel.root / "python"),
                    LEGACY_FIXTURE_HELPER_FD=str(creator),
                    LEGACY_FIXTURE_FINAL_PID=str(kernel.final.process.pid),
                    LEGACY_FIXTURE_HELPER_EXEC=(shutil.which("sleep") or "")
                    if kernel.mode.startswith("helper-exec")
                    else "",
                ),
                stdin=stdin,
                stdout=stdout,
            )
            kernel.helper.process = process
            kernel.helper.held = {
                "helper-exec-neutral": [],
                "helper-exec-extra-key": [42, 139],
            }.get(kernel.mode, [139])
            kernel.sysname(creator)
            kernel.record_delivery(1)
            return process
        finally:
            self.api_creator = None
            os.close(creator)


def _expect_creator(channel: socket.socket, descriptor: int) -> None:
    if input_shortcut_protocol.packet(channel) != {"creator": descriptor}:
        message = "Owned creator fixture did not become ready"
        raise RuntimeError(message)


def start_holder(descriptor: int, env: Mapping[str, str]) -> subprocess.Popen[bytes]:
    """Start an actual confined child holding only the specified creator."""
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    process: subprocess.Popen[bytes] | None = None
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed owned holder module with explicit inherited creator descriptors.
            [
                sys.executable,
                "-m",
                MODULE,
                "holder",
                str(child.fileno()),
                str(descriptor),
            ],
            env=env,
            pass_fds=(child.fileno(), descriptor),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            start_new_session=True,
        )
        child.close()
        parent.settimeout(3)
        _expect_creator(parent, descriptor)
    except BaseException:
        if process is not None:
            cleanup_process(process)
        raise
    else:
        return process
    finally:
        parent.close()
        child.close()


def cleanup_process(child: subprocess.Popen[bytes]) -> None:
    """Reap the actual owned child after bounded TERM then KILL."""
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=3)


def cleanup_consumer(child: subprocess.Popen[bytes], path: Path) -> None:
    """Reap the final owner and close its control pipes and modeled event socket."""
    cleanup_process(child)
    for stream in (child.stdin, child.stdout):
        if stream is not None:
            stream.close()
    with suppress(FileNotFoundError):
        path.unlink()


def start_consumer(
    descriptor: int, directory: Path, env: Mapping[str, str]
) -> subprocess.Popen[bytes]:
    """Pin real completion credentials and final creator in the same child."""
    process = subprocess.Popen(  # noqa: S603 - fixed owned consumer module with an explicitly inherited final creator.
        [sys.executable, "-m", MODULE, "final-consumer", str(directory)],
        env=env,
        pass_fds=(descriptor,),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        if (
            process.stdout is None
            or not select.select([process.stdout], [], [], 3)[0]
            or process.stdout.readline() != b"ready\n"
        ):
            message = "Owned final completion consumer did not become ready"
            raise RuntimeError(message)  # noqa: TRY301 - startup refusal must reap the owned child and close its streams/socket through the same cleanup boundary.
    except BaseException:
        cleanup_consumer(process, directory / "completion-events")
        raise
    return process
