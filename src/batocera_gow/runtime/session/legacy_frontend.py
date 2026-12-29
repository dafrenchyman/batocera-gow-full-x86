"""Own stock legacy frontend restart, suspend and quit policy."""

import os
import selectors
import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import ClassVar

from batocera_gow.runtime.resources import RUNTIME_ROOT

from .configuration import executable, fail
from .process import ProcessSupervisor

HERE = RUNTIME_ROOT


class Frontend(ProcessSupervisor):
    """Manage stock ES restart, suspend and quit without appliance services."""

    FLAGS: ClassVar[tuple[str, ...]] = (
        "restart.please",
        "shutdown.please",
        "reboot.please",
        "suspend.please",
    )

    def run(
        self,
        env: Mapping[str, str],
        temporary: Path = Path("/tmp"),  # noqa: S108  # Stock ES flag directory.
        command: Sequence[str] | None = None,
    ) -> int:
        """Run ES with owned children and restore the caller's working directory."""
        with ExitStack() as cleanup:
            directory = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            cleanup.callback(os.close, directory)
            cleanup.callback(os.fchdir, directory)
            try:
                return self._run(env, temporary, command, cleanup)
            finally:
                self.close()

    def _run(
        self,
        env: Mapping[str, str],
        temporary: Path,
        command: Sequence[str] | None,
        cleanup: ExitStack,
    ) -> int:
        self.install_signals()
        os.chdir("/userdata")
        if command is None:
            command = (
                "emulationstation",
                "--windowed",
                "--exit-on-reboot-required",
            )
        again = False
        if env.get("GOW_NATIVE_RESULTS"):
            ready_flag = temporary / "emulationstation.ready"
            if ready_flag.exists() or ready_flag.is_symlink():
                fail("native frontend requires a fresh private readiness flag")
            # Keep the normal frontend command and app identity. This read-only
            # observer inherits the authenticated session as an owned child.
            self.spawn(
                [sys.executable, str(HERE / "native_diagnostics.py"), "frontend"],
                env=env,
            )
        for name in self.FLAGS:
            cleanup.callback((temporary / name).unlink, missing_ok=True)
        while not self.stopping:
            # Language changes take effect on the next stock ES restart.
            # Read the stock language preference without invoking a shell.
            locale = subprocess.run(  # noqa: S603
                [executable("batocera-settings-get"), "system.language"],
                check=False,
                text=True,
                stdout=subprocess.PIPE,
            ).stdout.strip()
            language = (locale or "en_US") + ("" if "." in locale else ".UTF-8")
            env = dict(env, LANG=language, LC_ALL=language)
            status = self.run_child(
                [*command, *(["--no-startup-game"] if again else [])], env
            )
            active = {name for name in self.FLAGS if (temporary / name).exists()}
            for name in active:
                (temporary / name).unlink()
            if active & {"shutdown.please", "reboot.please"}:
                return 0
            if "suspend.please" in active:
                self._wait_for_resume(temporary)
                again = True
                continue
            if "restart.please" not in active:
                return status
            again = True
        return 0

    def _wait_for_resume(self, temporary: Path) -> None:
        """Own the stock resume FIFO only for this suspended frontend interval."""
        fifo = temporary / "es-resume.fifo"
        if fifo.exists() or fifo.is_symlink():
            fail("conflicting resume FIFO")
        os.mkfifo(fifo, 0o600)
        try:
            descriptor = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(descriptor, selectors.EVENT_READ)
                    while not self.stopping:
                        if selector.select(0.1) and os.read(descriptor, 4096):
                            break
            finally:
                os.close(descriptor)
        finally:
            fifo.unlink(missing_ok=True)
        if self.stopping:
            raise InterruptedError(128 + (self.signal_number or signal.SIGTERM))
