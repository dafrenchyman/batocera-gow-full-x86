"""Bounded xenia first use observations for owned emulator diagnostics."""

import base64
import os
import select
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.diagnostics.emulators.configuration import MAX_FIRST_USE_BYTES
from batocera_gow.runtime.diagnostics.emulators.metadata.command import (
    close_partial_output,
)
from batocera_gow.runtime.diagnostics.emulators.xenia import observer as xenia
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.system.pipe_scan import sample_pipe_writers
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.resources import publish_json


class XeniaFirstUseCommand:
    """Own the first-use helper and its output within one fixed deadline."""

    def __init__(
        self,
        *,
        argv: list[str],
        environment: Mapping[str, str],
        directory: Path,
        operation: dict[str, object],
    ) -> None:
        """Acquire private readers before the sole bounded helper creation."""
        self.output, self.stdout_writer = PrivateOutput.open_pipe()
        try:
            self.errors, self.stderr_writer = PrivateOutput.open_pipe()
        except BaseException as error:
            close_partial_output(
                output=self.output, writer=self.stdout_writer, failure=error
            )
            raise
        self.argv = argv
        self.environment = environment
        self.directory = directory
        self.operation = operation
        self.child: subprocess.Popen[bytes] | None = None
        self.pin: OwnedProcess | None = None
        self.failure: BaseException | None = None
        self.stderr_at_refusal: dict[str, object] | None = None

    def execute(self, deadline: float) -> bytes | None:
        """Run and drain inside the existing ten-second helper deadline."""
        try:
            self.operation["output_observation"] = "ready-before-creation"
            publish_json(
                self.directory / "xenia-first-use-operation.json", self.operation
            )
            self.child = subprocess.Popen(  # noqa: S603 - immutable stock Wine and installed first-use helper.
                self.argv,
                env=self.environment,
                stdout=self.stdout_writer,
                stderr=self.stderr_writer,
            )
        finally:
            os.close(self.stdout_writer)
            os.close(self.stderr_writer)
        self.operation["pid"] = self.child.pid
        try:
            self.pin = OwnedProcess(self.child.pid)
        except (ProcessLookupError, FileNotFoundError):
            self.operation["process_coverage"] = "missed"
        except OSError as error:
            self.operation["process_coverage"] = "unavailable"
            self.operation["observation_error"] = {
                "class": type(error).__name__,
                "errno": error.errno,
            }
        else:
            self.operation.update(process_coverage="observed", start=self.pin.start)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(self.argv, 10)
        self.child.wait(timeout=remaining)
        self.operation["helper_exited_before_deadline"] = time.monotonic() < deadline
        remaining = deadline - time.monotonic()
        payload = (
            self.output.read_complete(timeout=remaining) if remaining > 0 else None
        )
        remaining = deadline - time.monotonic()
        diagnostic = (
            self.errors.read_complete(timeout=remaining) if remaining > 0 else None
        )
        if diagnostic is None:
            self.stderr_at_refusal = self._sample_stderr_at_refusal()
        require(
            payload is not None and diagnostic is not None,
            "Xenia first-use output incomplete",
        )
        return payload

    def _sample_stderr_at_refusal(self) -> dict[str, object]:
        """Distinguish a surviving writer from a reader that has not seen EOF."""
        try:
            descriptor, inode = self.errors.pipe_reader_identity()
            poller = select.poll()
            poller.register(descriptor, select.POLLIN)
            events = poller.poll(0)
            mask = events[0][1] if events else 0
        except (OSError, ValueError) as error:
            return {"status": "unavailable", "errno": getattr(error, "errno", None)}
        if mask & select.POLLNVAL:
            return {"status": "invalid", "mask": mask}
        observed = time.monotonic()
        result: dict[str, object] = {
            "status": "sampled",
            "observed_monotonic": observed,
            "mask": mask,
            "hangup": bool(mask & select.POLLHUP),
        }
        if not result["hangup"]:
            result["writers"] = sample_pipe_writers(
                proc=Path("/proc"),
                deadline=observed + 0.1,
                pipes={"stderr": inode},
                include_comm=True,
            )
        return result

    def stop(self) -> None:
        """Stop an unfinished helper without granting more execution time."""
        try:
            if self.child is not None and self.child.poll() is None:
                self.operation["cleanup_terminated"] = True
                self.child.kill()
                self.child.wait(timeout=1)
        except (OSError, subprocess.SubprocessError) as error:
            self.operation["cleanup_failure"] = {
                "class": type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
                "message": str(error)[:8192],
            }
            if self.failure is None:
                self.failure = error

    def retain(self) -> None:
        """Settle diagnostic readers and preserve bytes before publication."""
        settle = time.monotonic() + 0.25
        self.output.read_complete(timeout=0.25)
        remaining = settle - time.monotonic()
        if remaining > 0:
            self.errors.read_complete(timeout=remaining)
        stdout, stdout_state = self.output.snapshot_original()
        stderr, stderr_state = self.errors.snapshot_original()
        self.operation.update(
            returncode=self.child.returncode if self.child is not None else None,
            stdout_bytes=stdout_state["observed_bytes"],
            stderr_bytes=stderr_state["observed_bytes"],
            exit_observed=self.child is not None and self.child.returncode is not None,
            stdout_eof=stdout_state["eof"],
            stderr_eof=stderr_state["eof"],
        )
        if isinstance(self.failure, subprocess.TimeoutExpired):
            self.failure.output, self.failure.stderr = stdout, stderr
        try:
            publish_json(
                self.directory / "xenia-first-use-private.json",
                {
                    **self.operation,
                    "timed_out": isinstance(self.failure, subprocess.TimeoutExpired),
                    "stdout_base64": base64.b64encode(
                        stdout[:MAX_FIRST_USE_BYTES]
                    ).decode("ascii"),
                    "stdout_truncated": stdout_state["truncated"] is True
                    or len(stdout) > MAX_FIRST_USE_BYTES,
                    "stderr_base64": base64.b64encode(stderr[: xenia.MAX_BYTES]).decode(
                        "ascii"
                    ),
                    "stderr_truncated": stderr_state["truncated"] is True
                    or len(stderr) > xenia.MAX_BYTES,
                    "stdout_state": stdout_state,
                    "stderr_state": stderr_state,
                    **(
                        {"stderr_at_refusal": self.stderr_at_refusal}
                        if self.stderr_at_refusal is not None
                        else {}
                    ),
                },
            )
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            self.operation["retention_failure"] = {
                "category": type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if self.failure is None:
                raise

    def close(self) -> None:
        """Close both readers and then the helper pin, preserving the first error."""
        closers = [self.output.close, self.errors.close]
        if self.pin is not None:
            closers.append(self.pin.close)
        for close in closers:
            try:
                close()
            except (OSError, RuntimeError) as error:
                self.operation["close_failure"] = {
                    "class": type(error).__name__,
                    "errno": error.errno if isinstance(error, OSError) else None,
                }
                if self.failure is None:
                    self.failure = error

    def finish(self) -> None:
        """Finalize diagnostics before closing handles, including cancellation."""
        self.operation["completed_monotonic"] = time.monotonic()
        try:
            self.stop()
            self.retain()
        except (OSError, RuntimeError, ValueError, TypeError) as error:
            self.operation["diagnostic_failure"] = {
                "class": type(error).__name__,
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if self.failure is None:
                self.failure = error
        finally:
            self.close()
        if self.failure is not None:
            raise self.failure

    def run(self, deadline: float) -> tuple[subprocess.Popen[bytes], bytes]:
        """Preserve any original failure before fallible finalization."""
        try:
            payload = self.execute(deadline)
        except BaseException as error:
            self.failure = error
            self.operation["status"] = (
                "timed-out"
                if isinstance(error, subprocess.TimeoutExpired)
                else "failed"
            )
            raise
        else:
            self.operation["status"] = "returned"
        finally:
            self.finish()
        if self.child is None or payload is None:
            message = "Xenia first-use helper did not return complete output"
            raise ProbeError(message)
        return self.child, payload
