"""Borrow only display and executable boundaries around actual menu lifetimes."""

import errno
import os
import stat
import subprocess
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import TextIO

import pytest

import batocera_gow.common.files as native_files
from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.frontend import menu as frontend_menu
from batocera_gow.runtime.diagnostics.frontend import native_capture
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.session.process import launch_process


class MenuProbe:
    """Adapt only executable/display boundaries around the actual menu producer."""

    def __init__(self, directory: Path) -> None:
        """Borrow one owned directory and track only children started here."""
        self.directory = directory
        self.context = "wayland"
        self.log = directory / "retroarch-wayland.log"
        self.children: list[subprocess.Popen[bytes]] = []
        self.streams: list[tuple[TextIO, int]] = []

    def launch(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Run the existing real child fixture with the producer's actual stream."""
        assert command[0] == "/usr/bin/retroarch"
        assert stdout is not None
        assert not isinstance(stdout, int)
        self.streams.append((stdout, stdout.fileno()))
        child = launch_process(
            command=[
                sys.executable,
                str(Path(__file__).with_name("executable_fixtures") / "menu.py"),
                self.context,
            ],
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )
        self.children.append(child)
        return child

    def active(
        self, args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str]:
        """Observe live final-name absence before supplying synthetic activation."""
        assert args[0] == "/usr/bin/wlrctl"
        assert self.children[0].poll() is None
        assert not self.streams[0][0].closed
        assert not os.path.lexists(self.log)
        working = self.log.with_name(self.log.name + ".working")
        assert stat.S_IMODE(working.stat().st_mode) == 0o600
        with pytest.raises(FileNotFoundError):
            self.collect()
        return subprocess.CompletedProcess(args, 0, "retroarch: RetroArch\n", "")

    def run(
        self, protocol: str = "wayland"
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Invoke the public producer with actual process/credential validation."""
        self.context = "gl_sdl" if protocol == "x11" else "wayland"
        self.log = self.directory / f"retroarch-{protocol}.log"
        return frontend_menu.probe_menu(
            directory=self.directory,
            mode=ProducerMode(width=64, height=32, refresh=120),
            status={"compositor_pid": os.getpid()},
            protocol=protocol,
            deadline=time.monotonic() + 5,
        )

    def collect(self) -> bytes:
        """Use the maintained collector without copying its private-file policy."""
        directory = native_files.open_directory(self.directory)
        try:
            return native_files.read_at(
                directory, self.log.name, owner=(os.getuid(), os.getgid())
            )
        finally:
            os.close(directory)

    def assert_closed(self) -> None:
        """Require real child reaping and closed producer stream descriptors."""
        assert len(self.children) == 1
        child = self.children[0]
        assert child.returncode is not None
        with pytest.raises(ChildProcessError):
            os.waitpid(child.pid, os.WNOHANG)
        assert self.streams[0][0].closed
        with pytest.raises(OSError, match="Bad file descriptor") as closed:
            os.fstat(self.streams[0][1])
        assert closed.value.errno == errno.EBADF

    def close(self) -> None:
        """Clean up only this fixture's children and borrowed streams on failure."""
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
        for stream, _ in self.streams:
            stream.close()


@pytest.fixture
def menu_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[MenuProbe]:
    """Preserve actual producer/collector behavior around two external boundaries."""
    probe = MenuProbe(tmp_path)
    monkeypatch.setattr(frontend_menu, "launch_process", probe.launch)
    monkeypatch.setattr(subprocess, "run", probe.active)
    publish = resources.publish_bytes

    def closed_publication(path: Path, data: bytes) -> None:
        if path == probe.log:
            probe.assert_closed()
        publish(path, data)

    monkeypatch.setattr(frontend_menu, "publish_bytes", closed_publication)
    monkeypatch.setattr(native_capture, "publish_bytes", closed_publication)
    try:
        yield probe
    finally:
        probe.close()
