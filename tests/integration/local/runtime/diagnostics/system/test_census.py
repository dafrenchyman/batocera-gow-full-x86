"""Identify original pipe writers from owned process metadata."""

import os
import subprocess
import sys
import time
from pathlib import Path

from batocera_gow.runtime.diagnostics.system.pipe_scan import sample_pipe_writers
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import process_stat


def test_pipe_census_identifies_live_writer_by_inode(tmp_path: Path) -> None:
    """The sampler attributes only the still-open write end to a pinned actor."""
    output, writer = PrivateOutput.open_pipe()
    try:
        try:
            child = subprocess.Popen(  # noqa: S603 - maintained stdin-only child on the selected interpreter.
                [
                    sys.executable,
                    str(
                        Path(__file__).with_name("executable_fixtures")
                        / "stdin_wait.py"
                    ),
                ],
                stdin=subprocess.PIPE,
                stderr=writer,
            )
        finally:
            os.close(writer)
        with child:
            process = Path("/proc") / str(child.pid)
            (tmp_path / str(child.pid)).symlink_to(process, target_is_directory=True)
            # These procfs entries disappeared before the scanner could pin them.
            # More than a full receipt's worth must not crowd out a live writer.
            for pid in range(1 << 30, (1 << 30) + 40):
                (tmp_path / str(pid)).symlink_to(
                    Path("/proc") / str(pid), target_is_directory=True
                )
            _, inode = output.pipe_reader_identity()
            proof = sample_pipe_writers(
                proc=tmp_path,
                deadline=time.monotonic() + 1,
                pipes={"stderr": inode},
                include_comm=True,
            )
            assert proof["truncated"] is False
            assert proof["rows"] == [
                {
                    "status": "writer",
                    "channel": "stderr",
                    "fd": 2,
                    "access": "write-only",
                    "pid": child.pid,
                    "start": process_stat(child.pid)[1],
                    "comm": (process / "comm").read_text(encoding="ascii").strip(),
                }
            ]
            assert child.stdin is not None
            child.stdin.close()
            assert child.wait(timeout=2) == 0
            assert output.read_complete(timeout=2) == b""
    finally:
        output.close()
