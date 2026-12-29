"""Packaged legacy subprocess lifecycle and owned-resource cleanup."""

import json
import os
import shlex
import socket
import subprocess
import sys

import pytest

from batocera_gow.runtime.session import entrypoint, identity
from tests.integration.runtime.fixture_files import executable

from .fixture_state import FIXTURES, ProcessState, wait_for

pytestmark = pytest.mark.runtime


class TestProcesses:
    """Exercise process behavior while borrowing one concrete child owner."""

    fixture: ProcessState  # pyright: ignore[reportUninitializedInstanceVariable]

    @pytest.fixture(autouse=True)
    def prepare_processes(self, process_state: ProcessState) -> None:
        """Borrow the shared scripts, child list and environment without copying."""
        self.fixture = process_state

    def test_session_authenticated_readiness_and_cleanup(self) -> None:
        """Session authenticated readiness and cleanup."""
        self.fixture.session_tools()
        unrelated = subprocess.Popen(["/usr/bin/sleep", "60"], text=True)
        self.fixture.processes.append(unrelated)
        child = self.fixture.start("session")
        assert child.stderr is not None
        assert child.wait(timeout=8) == 0, child.stderr.read()
        assert unrelated.poll() is None
        self.fixture.assert_owned_dead()
        env = json.loads(
            (self.fixture.base / "frontend-env").read_text(encoding="utf-8")
        )
        assert env["XDG_RUNTIME_DIR"] == str(self.fixture.child_runtime)
        assert env["PULSE_SERVER"] == "unix:/run/session-pulse"
        assert env["DISPLAY"] == ":0"
        assert "WAYLAND_DISPLAY" not in env
        assert not (self.fixture.child_runtime / "Xauthority").exists()

    def test_root_owned_wayland_connection_survives_privilege_drop_for_bridge_only(
        self,
    ) -> None:
        """Root owned wayland connection survives privilege drop for bridge only."""
        self.fixture.session_tools(bridge_connect=True)
        uid, gid = 1234, 1235
        identity.account(uid, gid)
        os.chown(self.fixture.base, uid, gid)
        os.chown(self.fixture.child_runtime, uid, gid)
        path = self.fixture.base / "wayland-root"
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(str(path))
            path.chmod(0o700)
            listener.listen(1)
            listener.settimeout(5)
            before = path.stat()
            # The child only checks access to this fixture-owned Unix socket.
            denied = subprocess.run(  # noqa: S603
                [
                    sys.executable,
                    str(FIXTURES / "denied_socket.py"),
                    str(path),
                ],
                user=uid,
                group=gid,
                extra_groups=[],
                check=False,
            )
            assert denied.returncode == 0
            with entrypoint.connect_wayland(
                {
                    "XDG_RUNTIME_DIR": str(self.fixture.base),
                    "WAYLAND_DISPLAY": path.name,
                }
            ) as connection:
                self.fixture.env["WAYLAND_SOCKET"] = str(connection.fileno())
                child = self.fixture.start(
                    "session",
                    user=uid,
                    group=gid,
                    extra_groups=[],
                    pass_fds=(connection.fileno(),),
                )
                with listener.accept()[0] as peer:
                    peer.settimeout(5)
                    assert peer.recv(64) == b"bridge-connected"
                assert child.stderr is not None
                assert child.wait(timeout=8) == 0, child.stderr.read()
            after = path.stat()
            assert (after.st_uid, after.st_gid, after.st_mode) == (
                before.st_uid,
                before.st_gid,
                before.st_mode,
            )
        frontend_env = json.loads(
            (self.fixture.base / "frontend-env").read_text(encoding="utf-8")
        )
        assert "WAYLAND_SOCKET" not in frontend_env
        self.fixture.assert_owned_dead()

    def test_missing_hotkey_config_is_not_ignored_as_unmounted_input(self) -> None:
        """Missing hotkey config is not ignored as unmounted input."""
        self.fixture.session_tools()
        self.fixture.env["HOTKEY_FIXTURE_CONFIG"] = str(
            self.fixture.base / "missing-context"
        )
        child = self.fixture.start("session")
        assert child.wait(timeout=8) != 0
        assert child.stderr is not None
        assert "missing-context" in child.stderr.read()
        assert not (self.fixture.base / "frontend.pid").exists()
        self.fixture.assert_owned_dead()

    def test_bridge_death_ends_session_without_frontend_restart(self) -> None:
        """Bridge death ends session without frontend restart."""
        self.fixture.session_tools(bridge_lifetime=0.8, frontend_lifetime=60)
        child = self.fixture.start("session")
        assert child.wait(timeout=8) != 0
        self.fixture.assert_owned_dead()

    def test_readiness_timeout_never_launches_frontend(self) -> None:
        """Readiness timeout never launches frontend."""
        self.fixture.session_tools(ready=False)
        child = self.fixture.start("session")
        assert child.wait(timeout=15) != 0
        assert not (self.fixture.base / "frontend.pid").exists()
        self.fixture.assert_owned_dead()

    def test_term_cleans_owned_session_processes(self) -> None:
        """Term cleans owned session processes."""
        self.fixture.session_tools(frontend_lifetime=60)
        child = self.fixture.start("session")
        wait_for((self.fixture.base / "frontend.pid").exists)
        child.terminate()
        assert child.wait(timeout=8) == 143
        self.fixture.assert_owned_dead()

    def test_term_reaps_nested_frontend_group_even_when_es_ignores_term(self) -> None:
        """Term reaps nested frontend group even when es ignores term."""
        self.fixture.session_tools()
        self.fixture.es("ignore-term")
        self.fixture.env["FRONTEND"] = executable(
            self.fixture.bin / "frontend",
            f"""\
#!/bin/sh
exec {shlex.quote(sys.executable)} "$FIXTURE/driver.py" frontend
""",
        )
        child = self.fixture.start("session")
        wait_for((self.fixture.base / "es.pid").exists)
        child.terminate()
        assert child.wait(timeout=8) == 143
        self.fixture.assert_owned_dead()
