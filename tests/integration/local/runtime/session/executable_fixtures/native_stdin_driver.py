"""Change only this isolated process's fd0 around the real runtime boundary."""

import errno
import fcntl
import json
import os
import signal
import sys
import time
from functools import partial
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.display.producer import (
    ProducerMode,
    load_producer_mode,
)
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter
from batocera_gow.runtime.selection import profile_selection
from batocera_gow.runtime.session import native_client as runtime
from batocera_gow.runtime.session.process import ProcessSupervisor, launch_process


def owned_mode(path: Path) -> ProducerMode:
    """Model root ownership only, as in the existing native-client fixture."""
    real_stat = os.fstat

    def root_stat(descriptor: int) -> os.stat_result:
        info = list(real_stat(descriptor))
        info[4] = 0
        return os.stat_result(info)

    with patch.object(os, "fstat", root_stat):
        return load_producer_mode(path)


def closed_stdin() -> dict[str, object]:
    """Require fd0 to remain absent without opening an observation descriptor."""
    try:
        os.fstat(0)
    except OSError as error:
        if error.errno != errno.EBADF:
            raise
        return {"errno": error.errno}
    message = "Driver stdin was not closed"
    raise AssertionError(message)


def main() -> int:
    """Launch actual application/descendant processes and retain parent ownership."""
    mode, destination, requested_status = sys.argv[1:]
    root = Path(destination)
    command = [
        sys.executable,
        str(Path(__file__).with_name("native_stdin_consumer.py")),
        "application",
        destination,
        requested_status,
    ]
    handlers = {
        number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)
    }
    before: dict[str, object] = {}
    after: dict[str, object] = {}
    if mode != "inherited":
        os.close(0)
    if mode == "cloexec":
        descriptor = os.open(
            root / "home/userdata/system", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
        )
        assert descriptor == 0
        before = {
            "stat": list(os.fstat(0))[:3],
            "flags": fcntl.fcntl(0, fcntl.F_GETFD),
        }
        assert before["flags"] == fcntl.FD_CLOEXEC
    elif mode == "closed":
        before = closed_stdin()
    try:
        if mode == "inherited":
            owner = ProcessSupervisor(launch_process, time.monotonic, time.sleep)
            try:
                status = owner.run_child(command, os.environ)
            finally:
                owner.close()
        else:
            # Keep real output/timing/process code. Model only appliance privilege
            # prerequisites already modeled by the native-client test fixture.
            with (
                patch.object(runtime, "HOME", root / "home"),
                patch.object(runtime, "load_producer_mode", owned_mode),
                patch.object(
                    runtime,
                    "ResolutionAdapter",
                    partial(ResolutionAdapter, backend=root / "wlr-randr"),
                ),
            ):
                status = runtime.run_native_client(
                    command=command,
                    env=os.environ,
                    selection=profile_selection("batocera-v44-v3"),
                )
        if mode == "cloexec":
            after = {
                "stat": list(os.fstat(0))[:3],
                "flags": fcntl.fcntl(0, fcntl.F_GETFD),
            }
            assert before == after
            # Relative lookup requires fd0 still to be the original usable dirfd.
            assert os.stat("batocera.conf", dir_fd=0).st_size > 0
            after["usable_directory"] = True
        elif mode == "closed":
            after = closed_stdin()
        assert all(
            signal.getsignal(number) == handler for number, handler in handlers.items()
        )
        (root / "driver.json").write_text(
            json.dumps({"status": status, "before": before, "after": after}),
            encoding="utf-8",
        )
        return status
    finally:
        if mode == "cloexec":
            os.close(0)


if __name__ == "__main__":
    raise SystemExit(main())
