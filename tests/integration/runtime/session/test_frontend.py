"""Packaged frontend subprocess lifecycle and owned-resource cleanup."""

import json

import pytest

from .fixture_state import ProcessState, wait_for

pytestmark = pytest.mark.runtime


class TestProcesses:
    """Exercise process behavior while borrowing one concrete child owner."""

    fixture: ProcessState  # pyright: ignore[reportUninitializedInstanceVariable]

    @pytest.fixture(autouse=True)
    def prepare_processes(self, process_state: ProcessState) -> None:
        """Borrow the shared scripts, child list and environment without copying."""
        self.fixture = process_state

    def test_plain_exit_does_not_restart(self) -> None:
        """Plain exit does not restart."""
        self.fixture.es("exit")
        child = self.fixture.start("frontend")
        assert child.wait(timeout=5) == 7
        assert (
            len(
                (self.fixture.base / "launches")
                .read_text(encoding="utf-8")
                .splitlines()
            )
            == 1
        )

    def test_restart_consumes_flag_and_disables_startup_game(self) -> None:
        """Restart consumes flag and disables startup game."""
        self.fixture.es("restart.please")
        child = self.fixture.start("frontend")
        assert child.wait(timeout=5) == 0
        launches = [
            json.loads(line)
            for line in (self.fixture.base / "launches")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        assert len(launches) == 2
        assert "--no-startup-game" in launches[1]
        assert not (self.fixture.base / "restart.please").exists()

    def test_shutdown_and_reboot_end_session(self) -> None:
        """Shutdown and reboot end session."""
        for flag in ("shutdown.please", "reboot.please"):
            (self.fixture.base / "launches").unlink(missing_ok=True)
            self.fixture.es(flag)
            child = self.fixture.start("frontend")
            assert child.wait(timeout=5) == 0
            assert (
                len(
                    (self.fixture.base / "launches")
                    .read_text(encoding="utf-8")
                    .splitlines()
                )
                == 1
            )
            assert not (self.fixture.base / flag).exists()

    def test_suspend_term_is_interruptible(self) -> None:
        """Suspend term is interruptible."""
        self.fixture.es("suspend.please")
        child = self.fixture.start("frontend")
        wait_for((self.fixture.base / "es-resume.fifo").exists)
        child.terminate()
        assert child.wait(timeout=5) == 143
        assert not (self.fixture.base / "es-resume.fifo").exists()

    def test_suspend_resume_restarts_frontend(self) -> None:
        """Suspend resume restarts frontend."""
        self.fixture.es("suspend-once")
        child = self.fixture.start("frontend")
        wait_for((self.fixture.base / "es-resume.fifo").exists)
        with (self.fixture.base / "es-resume.fifo").open(
            "w", encoding="utf-8"
        ) as stream:
            stream.write("resume\n")
        assert child.wait(timeout=5) == 0
        assert (
            len(
                (self.fixture.base / "launches")
                .read_text(encoding="utf-8")
                .splitlines()
            )
            == 2
        )
