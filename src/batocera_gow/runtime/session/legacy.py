"""Own legacy Xwayland, stock hotkeys and session child teardown."""

import os
import secrets
import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import TextIO

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.timing_default import supply_timing_default
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .configuration import executable, fail
from .environment import normalize_audio, nvidia_environments, require_alsa_pulse
from .identity import HOME, numeric, session_resolution
from .process import ProcessSupervisor

HERE = RUNTIME_ROOT


def _write_session_log(log: TextIO, path: Path) -> None:
    """Flush the owned bridge log after its processes have finished."""
    log.flush()
    sys.stderr.write(path.read_text(encoding="utf-8") + "\n")


class LegacySession(ProcessSupervisor):
    """Own the legacy stock-hotkey/Xwayland/Openbox session and child teardown."""

    def run(self, command: Sequence[str], env: Mapping[str, str]) -> int:
        """Run the frontend and clean up even when display setup fails.

        WAYLAND_SOCKET transfers ownership of the inherited connected descriptor.
        The environment and process-factory resources remain borrowed.
        """
        with ExitStack() as cleanup:
            wayland_fd = (
                numeric(env["WAYLAND_SOCKET"], "WAYLAND_SOCKET")
                if "WAYLAND_SOCKET" in env
                else None
            )
            if wayland_fd is not None:
                cleanup.callback(os.close, wayland_fd)
            try:
                return self._run(command, env, cleanup, wayland_fd)
            finally:
                # ES needs its own shutdown grace before its parent escalates.
                self.close(grace=6)

    def _run(
        self,
        command: Sequence[str],
        env: Mapping[str, str],
        cleanup: ExitStack,
        wayland_fd: int | None,
    ) -> int:
        self.install_signals()
        runtime = Path(env["GOW_CHILD_RUNTIME"])
        bridge_env, app_env = nvidia_environments(
            env=env, runtime=runtime, role="legacy-x11"
        )
        require_alsa_pulse()
        normalize_audio(app_env)
        resolution = session_resolution(env)
        mode = ProducerMode.from_environment(env)
        cookie = runtime / "Xauthority"
        cookie.touch(mode=0o600, exist_ok=False)
        cleanup.callback(cookie.unlink, missing_ok=True)
        # GOW_XAUTH is the explicitly selected bridge executable, never shell text.
        subprocess.run(  # noqa: S603
            [
                env["GOW_XAUTH"],
                "-f",
                str(cookie),
                "add",
                ":0",
                ".",
                secrets.token_hex(16),
            ],
            check=True,
            timeout=5,
        )
        bridge_env["XAUTHORITY"] = str(cookie)
        log = cleanup.enter_context(
            (runtime / "xwayland.log").open("w", encoding="utf-8")
        )
        cleanup.callback(_write_session_log, log, runtime / "xwayland.log")
        try:
            bridge = self.spawn(
                [
                    env["GOW_XWAYLAND"],
                    ":0",
                    "-noreset",
                    "-fullscreen",
                    "-geometry",
                    resolution,
                    "-nolisten",
                    "tcp",
                    "-auth",
                    str(cookie),
                ],
                bridge_env,
                stdout=log,
                stderr=subprocess.STDOUT,
                pass_fds=() if wayland_fd is None else (wayland_fd,),
            )
            app_env.update(
                DISPLAY=":0",
                XAUTHORITY=str(cookie),
                HOME="/userdata/system",
                XDG_SESSION_TYPE="x11",
                SDL_VIDEODRIVER="x11",
                SDL_VIDEO_DRIVER="x11",
                QT_QPA_PLATFORM="xcb",
                XDG_RUNTIME_DIR=str(runtime),
            )
            for name in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET", "SWAYSOCK"):
                app_env.pop(name, None)
            self._wait_for_display(bridge, app_env)
            # Stock configgen queries the primary RandR output, not screen size.
            # Only stock output selection is requested in this owned container.
            subprocess.run(  # noqa: S603
                [executable("batocera-resolution"), "setOutput", "auto"],
                env=app_env,
                check=True,
                timeout=10,
            )
            timing = supply_timing_default(home=HOME, producer_refresh=mode.refresh)
            sys.stderr.write(
                f"gow-full-x86: timing default {timing.disposition}, "
                f"producer nominal {mode.refresh} Hz\n"
            )
            for problem in timing.problems:
                sys.stderr.write(f"gow-full-x86: {problem}\n")
            bus = runtime / "bus"
            app_env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=" + str(bus)
            dbus = self.spawn(
                [
                    "dbus-daemon",
                    "--session",
                    "--nofork",
                    "--address=" + app_env["DBUS_SESSION_BUS_ADDRESS"],
                ],
                app_env,
            )
            deadline = self._monotonic() + 5
            while not bus.exists():
                self.check([bridge, dbus])
                if self._monotonic() > deadline:
                    fail("D-Bus readiness timed out")
                self._sleep(0.05)
            openbox = self.spawn(
                ["openbox", "--config-file", "/etc/openbox/rc.xml"], app_env
            )
            hotkeys = self.spawn(
                [sys.executable, str(HERE / "runtime.py"), "hotkeys"], app_env
            )
            self._wait_for_hotkeys([bridge, dbus, openbox, hotkeys], hotkeys)
            # Keep the stock hotkey context command and its unchanged arguments.
            subprocess.run(  # noqa: S603
                [executable("hotkeygen"), "--default-context"],
                env=app_env,
                check=True,
                timeout=5,
            )
            frontend = self.spawn(command, app_env)
            while frontend.poll() is None:
                self.check([bridge, dbus, openbox, hotkeys])
                self._sleep(0.05)
            return frontend.wait()
        finally:
            log.flush()
            # The cleanup stack emits the complete log after owned children stop.

    def _wait_for_hotkeys(
        self,
        roles: Sequence[subprocess.Popen[bytes]],
        hotkeys: subprocess.Popen[bytes],
    ) -> None:
        """Require the stock reload handler while all original roles remain alive."""
        deadline = self._monotonic() + 5
        while True:
            self.check(roles)
            status = Path(f"/proc/{hotkeys.pid}/status").read_text(encoding="utf-8")
            if any(
                line.startswith("SigCgt:")
                and int(line.split()[1], 16) & (1 << (signal.SIGHUP - 1))
                for line in status.splitlines()
            ):
                break
            if self._monotonic() >= deadline:
                fail("hotkeygen reload-handler readiness timed out")
            self._sleep(0.05)

    def _wait_for_display(
        self, bridge: subprocess.Popen[bytes], app_env: Mapping[str, str]
    ) -> None:
        """Require authenticated X11 access before starting stock consumers."""
        deadline = self._monotonic() + 10
        while True:
            self.check([bridge])
            try:
                # This read-only stock probe receives only the authenticated env.
                probe = subprocess.run(  # noqa: S603
                    [executable("xset"), "q"],
                    env=app_env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=min(1, max(0.01, deadline - self._monotonic())),
                )
                if probe.returncode == 0:
                    break
            except subprocess.TimeoutExpired:
                pass
            if self._monotonic() >= deadline:
                fail("authenticated Xwayland readiness timed out after ten seconds")
            self._sleep(0.05)


def require_legacy_display(selection: ImageSelection) -> None:
    """Refuse an unimplemented display path rather than launch the wrong stack."""
    if selection.display_backend != "xwayland-openbox":
        fail("Configured stock LabWC cannot use the Xwayland/Openbox session path")
