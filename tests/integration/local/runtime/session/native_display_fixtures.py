"""Owned process and stock boundary fixtures for native display lifetimes."""

import fcntl
import os
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import TextIO

import pytest

import batocera_gow.runtime.input.hook as input_hook
import batocera_gow.runtime.input.shortcut.service as input_shortcut_service
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.session import labwc, labwc_processes
from batocera_gow.runtime.session.labwc import NativeSession
from batocera_gow.runtime.session.process import launch_process


@dataclass
class OwnedFinalNode:
    """Kernel-discovery stand-in, confined to the owned lifetime fixture."""

    path: Path


@dataclass
class OwnedFinal:
    """Borrow the actual daemon pin, replacing unavailable device discovery only."""

    process: OwnedProcess
    node: OwnedFinalNode
    closed: bool = False

    def valid(self) -> bool:
        """Keep process identity genuine throughout the display lifetime."""
        return self.process.valid()

    def summary(self) -> dict[str, object]:
        """Supply only this fixture's final-device metadata to the status writer."""
        return {"role": "final", "source_pid": self.process.pid}

    def close(self) -> None:
        """Record release without closing the borrowed daemon pin."""
        self.closed = True


@dataclass
class StockDisplayProcesses:
    """Replace unavailable stock clients with real, independently reaped children."""

    runtime: Path
    sleeper: str
    children: dict[str, subprocess.Popen[bytes]]
    finals: list[OwnedFinal]
    resources: ExitStack
    compositor_command: Sequence[str] | None = None

    def __call__(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Start a real lifetime dependency in place of its unavailable stock client."""
        role = (
            "bus"
            if command[0] == "dbus-daemon"
            else "daemon"
            if command[-4].endswith("stock_hotkeys.py")
            else "compositor"
        )
        if role == "bus":
            (self.runtime / "bus").touch()
        child = launch_process(
            command=self.compositor_command
            if role == "compositor" and self.compositor_command is not None
            else [self.sleeper, "60"],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.resources.callback(reap_display_child, child)
        self.children[role] = child
        return child

    def bind_boundaries(
        self, supervisor: NativeSession, patch: pytest.MonkeyPatch
    ) -> None:
        """Model unavailable stock runtime preparation and kernel-device discovery."""
        patch.setattr(
            supervisor,
            "start_private_udev",
            partial(self.start_private_udev, supervisor),
        )
        patch.setattr(supervisor, "_final_keyboard", self.final_keyboard)
        # The stand-in compositor is an owned sleep/Python child, not LabWC;
        # no stock public API or compatibility library is loaded by this fixture.
        patch.setattr(labwc_processes, "prepare_parent_pointer", unchanged_hardware)
        # Root ownership is an external host boundary here; the separate
        # numeric-root control fixture checks actual ownership and credentials.
        patch.setattr(
            input_shortcut_service,
            "os",
            SimpleNamespace(**{**vars(os), "chown": self.root_control_owner}),
        )
        patch.setattr(labwc, "prepare_shortcut_directory", self.shortcut_directory)
        patch.setattr(
            input_shortcut_service,
            "stock_shortcut_inspection",
            self.shortcut_inspection,
        )
        # Keep installation, inode and mount authority real. Only the
        # image's unavailable setpriv/interpreter execution is mapped to the host.
        patch.setattr(labwc, "RUNTIME_ROOT", Path("build-assets/runtime").resolve())
        patch.setattr(
            labwc_processes, "RUNTIME_ROOT", Path("build-assets/runtime").resolve()
        )
        patch.setattr(
            input_hook,
            "subprocess",
            SimpleNamespace(run=self.execute_hook),
        )

    def execute_hook(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str],
        capture_output: bool,
        timeout: float,
        check: bool,
    ) -> subprocess.CompletedProcess[bytes]:
        """Execute the actual installed bytes through the host's interpreter."""
        assert command[0] == "/fixture/setpriv"
        assert command[-3] == "--"
        assert command[-1] == "--admission"
        return subprocess.run(  # noqa: S603 - production-admitted installed script, fixed host interpreter.
            [sys.executable, *command[-2:]],
            env={
                **os.environ,
                **env,
                "PYTHONPATH": str(Path("src").resolve()),
            },
            capture_output=capture_output,
            timeout=timeout,
            check=check,
        )

    def root_control_owner(
        self, path: Path, uid: int, gid: int, *, follow_symlinks: bool
    ) -> None:
        """Model only unavailable root ownership, never input or service behavior."""
        assert path == self.runtime / "shortcut-control"
        assert uid == 0
        assert gid == os.getgid()
        assert not follow_symlinks

    def shortcut_directory(self, *, uid: int, gid: int) -> None:
        """Prepare actual ordinary stock state for the host fixture account."""
        path = self.runtime / "evmapy"
        path.mkdir(mode=0o700)
        assert (path.stat().st_uid, path.stat().st_gid) == (uid, gid)

    @contextmanager
    def shortcut_inspection(self, root: Path | None = None) -> Iterator[None]:
        """Use a real owned flock while root ancestry is modeled on the host."""
        assert root == self.runtime
        with (self.runtime / "shortcut-inspection.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def start_private_udev(
        self,
        supervisor: NativeSession,
        *,
        executable: str,
        env: Mapping[str, str],
        log: TextIO,
        resources: ExitStack,
    ) -> subprocess.Popen[bytes]:
        """Replace only the unavailable stock service with an owned real child."""
        del executable, resources
        child = launch_process(
            command=[self.sleeper, "60"],
            env=env,
            stdout=log,
            stderr=None,
            pass_fds=(),
        )
        self.resources.callback(reap_display_child, child)
        supervisor.children.append(child)
        self.children["udev"] = child
        return child

    def assert_closed(self, supervisor: NativeSession) -> None:
        """Check every external lifetime dependency and its private control root."""
        assert self.finals[0].closed
        assert all(child.returncode is not None for child in self.children.values())
        assert not self.runtime.exists()
        assert not supervisor.children

    def final_keyboard(
        self,
        *,
        daemon_pin: OwnedProcess,
        daemon: subprocess.Popen[bytes],
        bus: subprocess.Popen[bytes],
        gid: int,
    ) -> OwnedFinal:
        """Borrow the actual daemon identity, substituting external kernel discovery."""
        del daemon, bus, gid
        final = OwnedFinal(daemon_pin, OwnedFinalNode(Path("/dev/null")))
        self.finals.append(final)
        return final


def reap_display_child(child: subprocess.Popen[bytes]) -> None:
    """Reap each allocated dependency even when owner setup or assertions fail."""
    if child.poll() is None:
        child.terminate()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=5)
    for stream in (child.stdin, child.stdout, child.stderr):
        if stream is not None:
            stream.close()


def display_tree(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """Provide owned runtime, home, and immutable stock configuration observations."""
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    root_runtime = tmp_path / "root-runtime"
    home = tmp_path / "home"
    (home / "userdata/system").mkdir(parents=True)
    rules = tmp_path / "stock-rules"
    rules.write_text("<labwc_config/>\n")
    return runtime, root_runtime, home, rules


def unchanged_hardware(env: Mapping[str, str], **_resources: object) -> dict[str, str]:
    """Replace unavailable hardware preparation, retaining its input environment."""
    return dict(env)


def assert_terminal_failure(
    *,
    run: Callable[[], int],
    capture: pytest.CaptureFixture[str],
    terminal_record: str,
) -> None:
    """Check real terminal output, boundedness and descriptor rather than pathname."""
    assert run() == 7
    error = capture.readouterr().err
    assert terminal_record in error
    assert "discarded-prefix" not in error
    assert "untrusted-replacement" not in error
    assert len(error.encode()) <= 16512
