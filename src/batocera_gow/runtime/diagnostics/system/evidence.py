"""Entered-operation evidence and its sole private output drains."""

import base64
import json
import os
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.resources import publish_json

from .contracts import MAX_OPERATIONS
from .observations import failure

T = TypeVar("T")


class ProbeEvidence:
    """Retain bounded entered/completed operations and original private output."""

    def __init__(self, directory: Path) -> None:
        """Open one exclusive owner-only progress stream before probe actions."""
        info = directory.lstat()
        if (
            directory.is_symlink()
            or not stat.S_ISDIR(info.st_mode)
            or info.st_mode & 0o077
        ):
            message = "Private system evidence directory required"
            raise RuntimeError(message)
        self.directory = directory
        self.operations: list[dict[str, object]] = []
        descriptor = os.open(
            directory / "system-progress.jsonl",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
        )
        self.progress = os.fdopen(descriptor, "wb")
        self.active = "setup"
        self.check_cancelled: Callable[[], None] | None = None
        self.command_records: list[dict[str, object]] | None = None

    def checkpoint(self, name: str, status: str) -> None:
        """Commit the bounded current substep before its fallible operation."""
        payload = (
            json.dumps(
                {"operation": name, "status": status, "monotonic": time.monotonic()}
            ).encode()
            + b"\n"
        )
        self.progress.write(payload)
        self.progress.flush()
        os.fsync(self.progress.fileno())

    def run(  # noqa: PLR0915 - own cancellation, sole drains and publication in one operation.
        self, name: str, action: Callable[[], T], *, cleanup: bool = False
    ) -> T:
        """Capture output and refuse cancelled actions except owned cleanup."""
        if len(self.operations) >= MAX_OPERATIONS:
            message = "System probe operation bound exceeded"
            raise RuntimeError(message)
        self.active = name
        operation: dict[str, object] = {"name": name, "status": "entered"}
        self.operations.append(operation)
        self.command_records = []
        operation["children"] = self.command_records
        self.checkpoint(name, "entered")
        sys.stdout.flush()
        sys.stderr.flush()
        sinks: list[PrivateOutput] = []
        originals: list[int] = []
        try:
            for descriptor in (1, 2):
                original = os.dup(descriptor)
                originals.append(original)
                sink, writer = PrivateOutput.open_pipe()
                sinks.append(sink)
                try:
                    os.dup2(writer, descriptor)
                finally:
                    os.close(writer)
            try:
                if not cleanup and self.check_cancelled is not None:
                    self.check_cancelled()
                value = action()
                if not cleanup and self.check_cancelled is not None:
                    self.check_cancelled()
            except (
                OSError,
                RuntimeError,
                ValueError,
                TypeError,
                ImportError,
                subprocess.SubprocessError,
            ) as error:
                operation.update(status="failed", original_failure=failure(error))
                raise
            else:
                operation["status"] = "passed"
                return value
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            for descriptor, original in zip((1, 2), originals, strict=False):
                os.dup2(original, descriptor)
                os.close(original)
            incomplete = False
            for channel, sink in zip(("stdout", "stderr"), sinks, strict=False):
                try:
                    complete = sink.read_complete(timeout=1)
                    payload, observed = sink.snapshot_original()
                    operation[channel] = {
                        **observed,
                        "bytes_base64": base64.b64encode(payload).decode("ascii"),
                    }
                    incomplete |= complete is None
                finally:
                    sink.close()
            if incomplete and operation["status"] == "passed":
                operation["status"] = "failed"
                message = "System operation output did not reach bounded EOF"
                raise RuntimeError(message)
            self.checkpoint(name, str(operation["status"]))
            self.command_records = None

    def close(self) -> None:
        """Publish original observations even when the scenario itself refused."""
        try:
            publish_json(
                self.directory / "system-operations.json",
                {"schema": 1, "operations": self.operations},
            )
        finally:
            self.progress.close()
