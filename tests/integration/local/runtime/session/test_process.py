"""Distinguish session-owned process groups from borrowed caller resources."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from batocera_gow.runtime.session import process as session_process

from .executables import EXECUTABLE_FIXTURES


class TestProcessOwnership:
    """Distinguish owned session groups from unrelated caller processes."""

    def test_owned_groups_exit_unrelated_process_survives(
        self, supervisor: session_process.ProcessSupervisor, sleep_command: list[str]
    ) -> None:
        """Terminate owned groups without killing another independent session."""
        # The fixture resolves sleep and supplies only a fixed duration.
        with subprocess.Popen(sleep_command, start_new_session=True) as unrelated:  # noqa: S603
            try:
                child = supervisor.spawn(sleep_command)
                supervisor.close()
                assert child.poll() is not None
                with pytest.raises(ProcessLookupError):
                    os.killpg(child.pid, 0)
                assert unrelated.poll() is None
            finally:
                unrelated.terminate()
                unrelated.wait(timeout=5)

    def test_dead_required_process_fails(
        self, supervisor: session_process.ProcessSupervisor
    ) -> None:
        """Treat a completed required dependency as a session failure."""
        child = supervisor.spawn(
            [sys.executable, str(EXECUTABLE_FIXTURES / "required_exit.py")]
        )
        child.wait(timeout=5)
        with pytest.raises(RuntimeError):
            supervisor.check([child])

    def test_borrowed_output_stream_survives_owned_process_cleanup(
        self, tmp_path: Path, supervisor: session_process.ProcessSupervisor
    ) -> None:
        """Reap the child without closing the caller's supplied output stream."""
        with (tmp_path / "child.log").open("w+", encoding="utf-8") as stream:
            child = supervisor.spawn(
                [sys.executable, str(EXECUTABLE_FIXTURES / "stream_output.py")],
                stdout=stream,
            )
            child.wait(timeout=5)
            supervisor.close()
            assert not stream.closed
            stream.seek(0)
            assert stream.read() == "owned child\n"
            stream.write("caller still owns this stream\n")
