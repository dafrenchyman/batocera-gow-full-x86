"""Maintained pipe child process fixture with owned cleanup."""

import ctypes
import json
import os
import signal
import sys
from pathlib import Path

from batocera_gow.runtime.input.process_pins import process_stat


def hold_pipe(directory: Path, channel: str, scope: str) -> int:
    """Keep one original writer and one unrelated writer in the same process."""
    held = 1 if channel == "hold-stdout" else 2
    reader, writer = os.pipe()
    if os.fork() == 0:
        os.close(reader)
        os.close(3 - held)
        other_reader, other_writer = os.pipe()
        if scope == "denied":
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE
                message = "Cannot make fixture nondumpable"
                raise OSError(ctypes.get_errno(), message)
        pid = os.getpid()
        _, start = process_stat(pid)
        (directory / "proc" / str(pid)).symlink_to(Path("/proc") / str(pid))
        receipt = {
            "pid": pid,
            "uid": os.geteuid(),
            "gid": os.getegid(),
            "start": start,
            "fd": held,
            "inode": os.fstat(held).st_ino,
            "unrelated_fd": other_writer,
        }
        (directory / "inherited-writer.json").write_text(
            json.dumps(receipt), encoding="ascii"
        )
        os.write(writer, b"ready")
        os.close(writer)
        signal.pause()
        os.close(other_writer)
        os.close(other_reader)
        os._exit(0)
    os.close(writer)
    os.read(reader, 5)
    os.close(reader)
    return 23


if __name__ == "__main__":
    os.write(1, b"child stdout\x00\xff\n")
    os.write(2, b"original child stderr\x00\xfe\n")
    raise SystemExit(hold_pipe(Path(sys.argv[2]), sys.argv[1], sys.argv[3]))
