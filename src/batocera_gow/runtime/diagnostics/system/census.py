"""Optional bounded pre-cleanup writer metadata in the admitted proc view."""

import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.emulators.media.catalog import array, object_record
from batocera_gow.runtime.emulators.output import PrivateOutput

from .command_context import CommandContext
from .pipe_scan import PIPE_SCAN_BYTES, PIPE_SCAN_ROWS

_PIPE_CENSUS_WALL_SECONDS = 0.5
_PIPE_CENSUS_REPLY_SECONDS = 0.01


def _device_free_proc(observed: Mapping[str, object]) -> Path | None:
    """Require the admitted device-free init and its own procfs PID view."""
    if (
        observed.get("adapter") != "device-free-system"
        or os.getpid() != 1
        or os.geteuid() != 0
    ):
        return None
    proc = Path("/proc")
    if (proc / "self").readlink() != Path("1"):
        message = "Procfs does not expose the device-free PID namespace"
        raise OSError(message)
    return proc


def pipe_refusal(error: Exception, operation: str) -> dict[str, object]:
    """Retain fixed diagnostic codes without publishing helper argv or stderr."""
    row: dict[str, object] = {
        "status": "unavailable",
        "operation": operation,
        "errno": error.errno if isinstance(error, OSError) else None,
    }
    if isinstance(error, subprocess.CalledProcessError):
        row["exit"] = error.returncode
    return row


class PipeCensus:
    """Borrow the command owner's setup authority for one optional census."""

    def __init__(self, setup: CommandContext) -> None:
        """Keep only the shared setup reference."""
        self.setup = setup

    def _scan_command_pipes(
        self, *, proc: Path, app: bool, deadline: float, pipes: Mapping[str, int]
    ) -> dict[str, object]:
        """Run the fixed metadata scanner without inheriting either original pipe."""
        argv = [
            sys.executable,
            "-B",
            "-I",
            "-S",
            "-c",
            # Import from the loaded package's root without site or PYTHONPATH.
            (
                "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                "from batocera_gow.runtime.diagnostics.system.pipe_scan import main; "
                "raise SystemExit(main())"
            ),
            str(Path(__file__).resolve().parents[4]),
            str(proc),
            str(deadline - _PIPE_CENSUS_REPLY_SECONDS),
            str(pipes.get("stdout", 0)),
            str(pipes.get("stderr", 0)),
        ]
        if app:
            argv = self.setup.app_argv(argv)
        read_fd, write_fd = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
        try:
            try:
                child = self.setup.supervisor.spawn(
                    command=argv,
                    env=self.setup.environment,
                    stdout=write_fd,
                    stderr=subprocess.DEVNULL,
                )
            finally:
                os.close(write_fd)
            try:
                status = child.wait(timeout=max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                # Kill only the fixed helper. The original supervisor still owns
                # its reap and can start original command cleanup immediately.
                child.kill()
                raise
            self.setup.supervisor.children.remove(child)
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(argv, _PIPE_CENSUS_WALL_SECONDS)
            if status:
                raise subprocess.CalledProcessError(status, argv)
            payload = os.read(read_fd, PIPE_SCAN_BYTES + 1)
        finally:
            os.close(read_fd)
        if len(payload) > PIPE_SCAN_BYTES:
            raise OverflowError
        decoded: object = json.loads(payload)
        reply = object_record(decoded)
        expected = (
            (self.setup.uid, self.setup.gid) if app else (os.geteuid(), os.getegid())
        )
        if (reply.get("scanner_uid"), reply.get("scanner_gid")) != expected:
            message = "Pipe census credential differs"
            raise ValueError(message)
        return reply

    def record(
        self,
        record: dict[str, object],
        streams: Mapping[str, PrivateOutput],
    ) -> None:
        """Retain optional pre-cleanup evidence without replacing the EOF error."""
        entered = time.monotonic()
        rows: list[object] = []
        pipes: dict[str, int] = {}
        census: dict[str, object] = {
            "status": "unavailable",
            "pipes": pipes,
            "rows": rows,
            "truncated": False,
            "limited_by": None,
            "entered_monotonic": entered,
        }
        try:
            proc = _device_free_proc(self.setup.observed)
            if proc is None:
                return
            for channel, stream in streams.items():
                try:
                    _, pipes[channel] = stream.pipe_reader_identity()
                except (OSError, ValueError) as error:
                    rows.append(
                        {**pipe_refusal(error, "identify-reader"), "channel": channel}
                    )
            if pipes:
                reply = self._scan_command_pipes(
                    proc=proc,
                    app=record["app"] is True,
                    deadline=entered + _PIPE_CENSUS_WALL_SECONDS,
                    pipes=pipes,
                )
                sampled = array(reply.pop("rows"))
                space = PIPE_SCAN_ROWS - len(rows)
                if rows and reply["status"] == "sampled":
                    reply["status"] = "partial"
                if len(sampled) > space:
                    reply.update(status="partial", truncated=True, limited_by="rows")
                census.update(
                    {
                        key: reply[key]
                        for key in (
                            "status",
                            "scanner_uid",
                            "scanner_gid",
                            "truncated",
                            "limited_by",
                        )
                    }
                )
                rows.extend(sampled[:space])
        except Exception as error:  # noqa: BLE001 - preserve original failure and cleanup even if the optional census fails.
            rows.append(pipe_refusal(error, "sample-writers"))
            if isinstance(error, subprocess.TimeoutExpired):
                census.update(truncated=True, limited_by="time")
            elif isinstance(error, OverflowError):
                census.update(truncated=True, limited_by="output")
        census["completed_monotonic"] = time.monotonic()
        record["pipe_writers"] = census
