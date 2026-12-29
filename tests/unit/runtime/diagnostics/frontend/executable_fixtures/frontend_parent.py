"""Preserve native frontend executable fixtures/frontend parent contracts."""

import os
import sys
from pathlib import Path


def run_owned_frontend_parent() -> int:
    """Run this maintained helper with the fixture's dropped capabilities."""
    executable = sys.argv[1]
    gate_read, gate_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(gate_write)
        os.dup2(gate_read, 0)
        os.close(gate_read)
        os.execv(  # noqa: S606 - the fixture supplies its unique copied interpreter.
            executable,
            [
                executable,
                "-S",
                str(Path(__file__).parents[2] / "executable_fixtures/process.py"),
                str(Path(executable).parent),
            ],
        )
    os.close(gate_read)
    with os.fdopen(gate_write, "wb", buffering=0) as gate:
        while (request := os.read(0, 1)) == b"m":
            gate.write(request)
        if request != b"r":
            os.waitpid(pid, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_owned_frontend_parent())
