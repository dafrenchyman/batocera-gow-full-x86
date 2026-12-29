"""Own one packaged session fixture's children, scripts and environment."""

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.integration.runtime.fixture_files import (
    executable,
    fixture_executable,
)

FIXTURES = Path(__file__).with_name("executable_fixtures")


def wait_for(predicate: Callable[[], bool], timeout: float = 5) -> None:
    """Wait at most timeout seconds for a fixture-owned process condition."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            msg = "fixture condition timed out"
            raise AssertionError(msg)
        time.sleep(0.03)


class ProcessState:
    """Keep the tracked children and their shared temporary tree together."""

    base: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    bin: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    child_runtime: Path  # pyright: ignore[reportUninitializedInstanceVariable]
    env: dict[str, str]  # pyright: ignore[reportUninitializedInstanceVariable]
    driver: Path  # pyright: ignore[reportUninitializedInstanceVariable]

    def __init__(self) -> None:
        """Start tracking before any fixture preparation can launch children."""
        self.processes: list[subprocess.Popen[str]] = []

    def prepare_process_tree(self, base: Path) -> None:
        """Create owned executables and environment before any child is started."""
        self.base = base
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.child_runtime = self.base / "runtime"
        self.child_runtime.mkdir(mode=0o700)
        self.env = dict(
            os.environ,
            PATH=str(self.bin) + ":" + os.environ["PATH"],
            FIXTURE=str(self.base),
            GOW_CHILD_RUNTIME=str(self.child_runtime),
            GAMESCOPE_WIDTH="1280",
            GAMESCOPE_HEIGHT="720",
            GAMESCOPE_REFRESH="60",
            PULSE_SERVER="/run/session-pulse",
            PULSE_SINK="virtual_sink_fixture",
            PULSE_SOURCE="virtual_sink_fixture.monitor",
            XDG_RUNTIME_DIR="/run/wolf-parent",
            WAYLAND_DISPLAY="wayland-fixture",
        )
        Path("/userdata").mkdir(exist_ok=True)
        system = self.base / "userdata/system"
        system.mkdir(parents=True)
        (system / "batocera.conf").write_text(
            "# initialized fixture\n", encoding="utf-8"
        )
        executable(self.bin / "batocera-settings-get", "#!/bin/sh\nprintf en_US\n")
        self.driver = self.base / "driver.py"
        shutil.copyfile(FIXTURES / "process_driver.py", self.driver)

    def close_processes(self) -> None:
        """Stop only tracked fixture processes and release their temporary tree."""
        for child in self.processes:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
            if child.stderr:
                child.stderr.close()

    def start(
        self,
        action: str,
        *,
        user: int | None = None,
        group: int | None = None,
        extra_groups: list[int] | None = None,
        pass_fds: tuple[int, ...] = (),
    ) -> subprocess.Popen[str]:
        """Start a fixture driver with explicitly selected child privileges."""
        if user is not None or group is not None:
            system = self.base / "userdata/system"
            uid, gid = -1 if user is None else user, -1 if group is None else group
            os.chown(system, uid, gid)
            os.chown(system / "batocera.conf", uid, gid)
        # Driver and argv belong exclusively to the disposable process fixture.
        child = subprocess.Popen(  # noqa: S603
            [sys.executable, str(self.driver), action],
            env=self.env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            user=user,
            group=group,
            extra_groups=extra_groups,
            pass_fds=pass_fds,
        )
        self.processes.append(child)
        return child

    def es(self, action: str) -> str:
        """Install a frontend fixture with a data-selected lifecycle action."""
        self.env["FIXTURE_ES_ACTION"] = action
        return fixture_executable(
            self.bin / "emulationstation", FIXTURES / "emulationstation.py"
        )

    def session_tools(
        self,
        *,
        bridge_lifetime: float = 60,
        bridge_connect: bool = False,
        ready: bool = True,
        frontend_lifetime: float = 0.2,
    ) -> None:
        """Install subprocess fixtures without contacting a compositor or Wolf."""
        # These are lifecycle fixtures, not a compositor or a local Wolf server.
        # The readiness peer reads the actual private cookie and the bridge must
        # publish that same token before authentication can succeed.
        self.env.update(
            FIXTURE_BRIDGE_LIFETIME=str(bridge_lifetime),
            FIXTURE_BRIDGE_CONNECT="1" if bridge_connect else "0",
            FIXTURE_BRIDGE_READY="1" if ready else "0",
            FIXTURE_FRONTEND_LIFETIME=str(frontend_lifetime),
        )
        self.env["GOW_XAUTH"] = fixture_executable(
            self.bin / "xauth", FIXTURES / "session_tool.py"
        )
        self.env["GOW_XWAYLAND"] = fixture_executable(
            self.bin / "Xwayland", FIXTURES / "session_tool.py"
        )
        for name in ("xset", "batocera-resolution", "openbox", "hotkeygen"):
            fixture_executable(self.bin / name, FIXTURES / "session_tool.py")
        (self.base / "mapped-input").write_text("forwarded input", encoding="utf-8")
        self.env["FRONTEND"] = fixture_executable(
            self.bin / "frontend", FIXTURES / "session_tool.py"
        )

    def assert_owned_dead(self) -> None:
        """Require every recorded fixture-owned process to have been reaped."""
        for path in self.base.glob("*.pid"):
            pid = int(path.read_text(encoding="utf-8"))
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
