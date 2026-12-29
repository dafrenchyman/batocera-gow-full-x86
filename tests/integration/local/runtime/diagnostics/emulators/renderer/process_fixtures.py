"""Own real descriptor/map consumers and their readiness/settlement protocol."""

import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from batocera_gow.runtime.input.process_pins import OwnedProcess

HELPERS = Path(__file__).resolve().parents[1] / "probe_helpers"


@contextmanager
def child_files(
    paths: list[Path], *, mapped: bool = False
) -> Iterator[tuple[subprocess.Popen[bytes], OwnedProcess]]:
    """Borrow an actual child pin after its real open/map readiness protocol."""
    helper = "mapped_files.py" if mapped else "descriptor_consumer.py"
    child = subprocess.Popen(  # noqa: S603 - maintained fixture and test-owned file operands, never a shell.
        [sys.executable, "-S", str(HELPERS / helper), *(str(path) for path in paths)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    pin: OwnedProcess | None = None
    try:
        assert child.stdout is not None
        assert child.stdout.readline() == b"ready\n"
        pin = OwnedProcess(child.pid)
        yield child, pin
    finally:
        if child.stdin is not None:
            child.stdin.close()
        child.wait(timeout=3)
        if pin is not None:
            pin.close()
        for stream in (child.stdout, child.stderr):
            if stream is not None:
                stream.close()
