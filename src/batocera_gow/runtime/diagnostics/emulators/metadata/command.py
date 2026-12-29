"""Bounded metadata command observations for owned emulator diagnostics."""

import base64
import json
import os
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.session.process import unreaped_child_identity


def close_partial_output(
    *, output: PrivateOutput, writer: int, failure: BaseException
) -> None:
    """Close both acquired pipe ends without replacing a later creation error."""
    for role in ("writer", "reader"):
        try:
            if role == "writer":
                os.close(writer)
            else:
                output.close()
        except (OSError, RuntimeError) as error:
            failure.add_note(
                json.dumps(
                    {
                        "operation": "close-private-output-" + role,
                        "class": type(error).__name__,
                        "errno": error.errno if isinstance(error, OSError) else None,
                        "message": str(error)[:8192],
                    }
                )
            )


class _MetadataCommand:
    """Own informational child output through execution, retention and cleanup."""

    def __init__(
        self,
        arguments: list[str],
        *,
        role: str,
        directory: Path | None,
        environment: Mapping[str, str] | None,
    ) -> None:
        self.output, self.stdout_writer = PrivateOutput.open_pipe()
        try:
            self.errors, self.stderr_writer = PrivateOutput.open_pipe()
        except BaseException as error:
            close_partial_output(
                output=self.output, writer=self.stdout_writer, failure=error
            )
            raise
        self.arguments = arguments
        self.role = role
        self.directory = directory
        self.environment = environment
        self.child: subprocess.Popen[bytes] | None = None
        self.failure: BaseException | None = None
        self.observation: dict[str, object] = {
            "schema": 1,
            "role": role,
            "started_monotonic": time.monotonic(),
            "timeout_seconds": 5,
            "output_observation": "ready-before-creation",
            "process_coverage": "not-observed",
            "requested_argv": arguments,
        }

    def execute(self) -> tuple[bytes | None, bytes | None]:
        """Read both streams within the original execution and settlement bounds."""
        try:
            self.child = subprocess.Popen(  # noqa: S603 - fixed installed informational command at each caller.
                self.arguments,
                stdout=self.stdout_writer,
                stderr=self.stderr_writer,
                env=self.environment,
            )
        finally:
            os.close(self.stdout_writer)
            os.close(self.stderr_writer)
        self.observation["pid"] = self.child.pid
        try:
            parent, start = unreaped_child_identity(self.child)
            self.observation.update(parent=parent, start=start)
        except (ProcessLookupError, FileNotFoundError):
            self.observation["process_coverage"] = "missed"
        except OSError as error:
            self.observation["process_coverage"] = "unavailable"
            self.observation["observation_error"] = {
                "class": type(error).__name__,
                "errno": error.errno,
            }
        else:
            self.observation["process_coverage"] = "observed"
        self.child.wait(timeout=5)
        settle = time.monotonic() + 0.25
        stdout = self.output.read_complete(timeout=0.25)
        remaining = settle - time.monotonic()
        stderr = self.errors.read_complete(timeout=remaining) if remaining > 0 else None
        require(
            stdout is not None and stderr is not None,
            "Actual metadata output incomplete",
        )
        return stdout, stderr

    def stop(self) -> None:
        """Settle only this child, retaining a cleanup failure behind the original."""
        try:
            if self.child is not None and self.child.poll() is None:
                self.child.terminate()
                try:
                    self.child.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    self.child.kill()
                    self.child.wait(timeout=1)
        except (OSError, subprocess.SubprocessError) as error:
            self.observation["cleanup_failure"] = {
                "class": type(error).__name__,
                "message": str(error)[:8192],
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if self.failure is None:
                self.failure = error

    def retain(self) -> None:
        """Snapshot original bytes before fallible metadata publication."""
        settle = time.monotonic() + 0.25
        self.output.read_complete(timeout=0.25)
        remaining = settle - time.monotonic()
        if remaining > 0:
            self.errors.read_complete(timeout=remaining)
        original, state = self.output.snapshot_original()
        diagnostic, diagnostic_state = self.errors.snapshot_original()
        self.observation.update(
            returncode=self.child.returncode if self.child is not None else None,
            exit_observed=self.child is not None and self.child.returncode is not None,
            stdout_eof=state["eof"],
            stderr_eof=diagnostic_state["eof"],
            stdout_state=state,
            stderr_state=diagnostic_state,
            stdout_base64=base64.b64encode(original).decode("ascii"),
            stderr_base64=base64.b64encode(diagnostic).decode("ascii"),
            failure=(
                {
                    "class": type(self.failure).__name__,
                    "message": str(self.failure)[:8192],
                    "errno": self.failure.errno
                    if isinstance(self.failure, OSError)
                    else None,
                }
                if self.failure is not None
                else None
            ),
        )
        if isinstance(self.failure, subprocess.TimeoutExpired):
            self.failure.output, self.failure.stderr = original, diagnostic
        if self.directory is not None:
            try:
                publish_json(
                    self.directory / (self.role + "-metadata-private.json"),
                    self.observation,
                )
            except (OSError, RuntimeError, ValueError, TypeError) as error:
                if self.failure is None:
                    self.failure = error
                else:
                    self.failure.add_note(
                        "Metadata output retention failed: " + type(error).__name__
                    )

    def finish(self) -> None:
        """Preserve retention-before-close ordering even during cancellation."""
        try:
            self.stop()
            self.retain()
        finally:
            for close in (self.output.close, self.errors.close):
                try:
                    close()
                except (OSError, RuntimeError) as error:
                    if self.failure is None:
                        self.failure = error
        if self.failure is not None:
            raise self.failure


def metadata_output(
    arguments: list[str],
    *,
    role: str,
    directory: Path | None,
    environment: Mapping[str, str] | None = None,
) -> tuple[bytes, bytes, int]:
    """Own a five-second informational child and retain bytes before reduction."""
    command = _MetadataCommand(
        arguments, role=role, directory=directory, environment=environment
    )
    try:
        stdout, stderr = command.execute()
    except BaseException as error:
        command.failure = error
        raise
    finally:
        command.finish()
    child = command.child
    if child is None or child.returncode is None or stdout is None or stderr is None:
        message = "Owned metadata child did not complete"
        raise ProbeError(message)
    return stdout, stderr, child.returncode
