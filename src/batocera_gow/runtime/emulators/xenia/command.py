"""Run bounded Wine commands with one child, pipe and private-evidence lifetime."""

import os
import selectors
import signal
import subprocess
import time
from collections.abc import Callable, Mapping
from contextlib import suppress
from pathlib import Path

from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.emulators.xenia.errors import ReadinessError
from batocera_gow.runtime.session.process import unreaped_child_identity

_MAX_OUTPUT = 64 * 1024


class WineCommand:
    """Own command deadlines, original observations and process-group cleanup."""

    def __init__(
        self,
        *,
        wine64: Path,
        timeout: float,
        observer: Callable[[dict[str, object]], None] | None,
    ) -> None:
        """Borrow readiness's admitted executable, seconds bound and observer."""
        self._wine64 = wine64
        self._timeout = timeout
        self._command_observer = observer

    def _observe_command(
        self,
        process: subprocess.Popen[bytes],
        observation: dict[str, object] | None,
        errors: PrivateOutput | None,
        *,
        event: str,
        error: BaseException | None,
    ) -> None:
        """Publish borrowed private bytes without changing guard admission."""
        if self._command_observer is None or observation is None:
            return
        if errors is not None:
            if event == "settled":
                deadline = observation.get("deadline_monotonic")
                remaining = (
                    max(0.001, float(deadline) - time.monotonic())
                    if isinstance(deadline, (int, float))
                    else 0.001
                )
                errors.read_complete(timeout=remaining)
            payload, state = errors.snapshot_original()
            observation["stderr"] = {**state, "bytes": payload}
        observation.update(
            event=event,
            exit=process.returncode,
            original_error=error,
            cleanup_required=event == "before-cleanup" and error is not None,
        )
        # Publication is secondary when the original command already refused.
        try:
            self._command_observer(dict(observation))
        except Exception as publication_error:
            if error is None:
                raise
            error.add_note(
                "Wine command observation failed: "
                f"{type(publication_error).__name__}: {str(publication_error)[:4096]}"
            )

    def run(  # noqa: C901, PLR0912, PLR0915 - one authoritative command deadline and owned failure-cleanup boundary.
        self,
        arguments: list[str],
        environment: Mapping[str, str],
        *,
        executable: Path | None = None,
    ) -> str:
        """Keep guard execution authoritative and optionally retain private facts."""
        observer = self._command_observer
        observation: dict[str, object] | None = None
        errors: PrivateOutput | None = None
        error_writer = subprocess.DEVNULL
        if observer is not None:
            errors, error_writer = PrivateOutput.open_pipe()
            observation = {
                "argv": [
                    str(self._wine64 if executable is None else executable),
                    *arguments,
                ],
                "started_monotonic": time.monotonic(),
                "timeout": self._timeout,
            }
        try:
            try:
                process = subprocess.Popen(  # noqa: S603 - Absolute configured Wine with fixed operation arguments.
                    [
                        str(self._wine64 if executable is None else executable),
                        *arguments,
                    ],
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=error_writer,
                    start_new_session=True,
                )
            except OSError as error:
                message = "Cannot execute stock Wine for Xbox360 readiness"
                raise ReadinessError(message) from error
            finally:
                if errors is not None:
                    os.close(error_writer)
            completed = False
            original_error: BaseException | None = None
            identity_error: OSError | None = None
            try:
                if observation is not None:
                    observation["pid"] = process.pid
                    try:
                        parent, start = unreaped_child_identity(process)
                    except OSError as error:
                        identity_error = error
                        observation["identity_failure"] = {
                            "class": type(error).__name__,
                            "message": str(error)[:4096],
                            "errno": error.errno,
                        }
                    else:
                        observation.update(parent=parent, start=start)
                response = self._read_response(process, observation)
            except ReadinessError as error:
                original_error = error
                raise
            except subprocess.TimeoutExpired as error:
                message = "Winebus readiness command timed out; launch refused"
                original_error = ReadinessError(message)
                raise original_error from error
            except OSError as error:
                message = "Cannot read Wine readiness response; launch refused"
                original_error = ReadinessError(message)
                raise original_error from error
            else:
                completed = True
                if identity_error is not None:
                    # The original reader has drained and waited. Missing
                    # diagnostics refuse readiness, not the actual child result.
                    original_error = ReadinessError(
                        "Cannot establish Wine readiness child identity"
                    )
                    raise original_error from identity_error
                return response
            finally:
                try:
                    self._observe_command(
                        process=process,
                        observation=observation,
                        errors=errors,
                        event="before-cleanup",
                        error=original_error,
                    )
                finally:
                    if not completed:
                        # Never terminate a global server or another prefix.
                        with suppress(ProcessLookupError):
                            os.killpg(process.pid, signal.SIGKILL)
                        try:
                            process.wait(timeout=1)
                        except subprocess.TimeoutExpired as error:
                            message = (
                                "Wine readiness child did not stop after its timeout"
                            )
                            raise ReadinessError(message) from error
                    self._observe_command(
                        process=process,
                        observation=observation,
                        errors=errors,
                        event="settled",
                        error=original_error,
                    )
        finally:
            if errors is not None:
                errors.close()

    def _read_response(  # noqa: C901 - sole bounded stdout reader preserves partial failure output.
        self,
        process: subprocess.Popen[bytes],
        observation: dict[str, object] | None = None,
    ) -> str:
        """Bound pipe draining even when a descendant outlives the command process."""
        output = bytearray()
        deadline = time.monotonic() + self._timeout
        if observation is not None:
            observation["deadline_monotonic"] = deadline
        eof = False
        read_failed = False
        try:
            if process.stdout is None:
                message = "Cannot read Wine readiness response"
                raise ReadinessError(message)
            with process.stdout, selectors.DefaultSelector() as selector:
                os.set_blocking(process.stdout.fileno(), False)
                selector.register(process.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        message = "Winebus readiness command timed out; launch refused"
                        raise ReadinessError(message)
                    for key, _ in selector.select(remaining):
                        chunk = os.read(key.fd, 8192)
                        if not chunk:
                            eof = True
                            selector.unregister(key.fileobj)
                            continue
                        output.extend(chunk)
                        if len(output) > _MAX_OUTPUT:
                            message = (
                                "Winebus readiness response exceeded its output limit"
                            )
                            raise ReadinessError(message)
                status = process.wait(timeout=max(0.001, deadline - time.monotonic()))
            if status != 0:
                message = (
                    "Stock Wine could not complete Xbox360 readiness; launch refused"
                )
                raise ReadinessError(message)
            return output.decode("utf-8", errors="replace")
        except OSError:
            read_failed = True
            raise
        finally:
            if observation is not None:
                observation["stdout"] = {
                    "bytes": bytes(output[:_MAX_OUTPUT]),
                    "observed_bytes": len(output),
                    "eof": eof,
                    "truncated": len(output) > _MAX_OUTPUT,
                    "read_failed": read_failed,
                }
            output.clear()
