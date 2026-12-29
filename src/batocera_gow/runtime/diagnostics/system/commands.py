"""One bounded command, natural waiter, pipe capture and failure cleanup lifetime."""

import base64
import math
import os
import select
import subprocess
import time
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from dataclasses import dataclass

from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.session.process import (
    ProcessSupervisor,
    unreaped_child_identity,
)

from .census import PipeCensus, pipe_refusal
from .command_context import CommandContext
from .contracts import APP_UMASK
from .observations import failure


def _poll_command_reader(sink: PrivateOutput) -> dict[str, object]:
    """Sample kernel pipe state without reading or waiting for the sole drain."""
    try:
        descriptor, _ = sink.pipe_reader_identity()
        poller = select.poll()
        poller.register(descriptor, select.POLLIN)
        ready = poller.poll(0)
    except (OSError, ValueError) as error:
        return pipe_refusal(error, "poll-reader")
    mask = ready[0][1] if ready else 0
    if mask & select.POLLNVAL:
        return {"status": "invalid", "mask": mask}
    return {"status": "sampled", "mask": mask, "hangup": bool(mask & select.POLLHUP)}


def _complete_command_stream(
    sink: PrivateOutput,
    record: dict[str, object],
    channel: str,
    *,
    deadline: float | None,
) -> bytes | None:
    """Keep each original EOF decision separate from later stream snapshots."""
    entered = time.monotonic()
    timeout = 1.0 if deadline is None else max(0.0, min(1.0, deadline - entered))
    payload = sink.read_complete(timeout=timeout) if timeout else None
    completed = time.monotonic()
    if deadline is not None and completed >= deadline:
        payload = None
    reader_poll = _poll_command_reader(sink) if payload is None else None
    if reader_poll is not None:
        reader_poll["observed_monotonic"] = time.monotonic()
    completion = {
        **sink.observation(),
        "entered_monotonic": entered,
        "completed_monotonic": completed,
        "timeout_seconds": timeout,
        "complete": payload is not None,
    }
    if reader_poll is not None:
        completion["reader_poll"] = reader_poll
    record[channel + "_completion"] = completion
    return payload


def _command_snapshot(
    child: subprocess.Popen[bytes] | None,
    output: PrivateOutput,
    errors: PrivateOutput,
) -> dict[str, object]:
    """Detach actual child/pipe facts before cleanup can change their meaning."""
    observed: dict[str, object] = {
        "observed_monotonic": time.monotonic(),
        "exit": child.returncode if child is not None else None,
    }
    for channel, sink in (("stdout", output), ("stderr", errors)):
        payload, state = sink.snapshot_original()
        observed[channel + "_eof"] = state["eof"]
        observed[channel] = {
            **state,
            "bytes_base64": base64.b64encode(payload).decode("ascii"),
        }
    return observed


@dataclass
class _CommandCapture:
    """Keep one child and its original drains alive until shared cleanup."""

    argv: list[str]
    output: PrivateOutput
    errors: PrivateOutput
    record: dict[str, object]
    child: subprocess.Popen[bytes] | None = None

    def snapshot(self, supervisor: ProcessSupervisor) -> None:
        """Separate pre-cleanup command facts from later pipe state."""
        self.record.update(
            _command_snapshot(child=self.child, output=self.output, errors=self.errors),
            signal=supervisor.signal_number,
        )

    def settle(self) -> None:
        """Record post-cleanup facts and replay bounded bytes into the operation."""
        for sink in (self.output, self.errors):
            sink.read_complete(timeout=1)
        self.record["settled"] = _command_snapshot(
            child=self.child, output=self.output, errors=self.errors
        )
        for descriptor, sink in ((1, self.output), (2, self.errors)):
            payload, _ = sink.snapshot_original()
            view = memoryview(payload)
            while view:
                count = os.write(descriptor, view)
                view = view[count:]


class SystemCommands:
    """Borrow setup authority while owning each complete command lifetime."""

    def __init__(self, setup: CommandContext) -> None:
        """Retain the single setup owner, not a copy of its mutable state."""
        self.setup = setup
        self.census = PipeCensus(setup)

    def _finish_failed_command(
        self,
        record: dict[str, object],
        error: Exception,
        *,
        output: PrivateOutput,
        errors: PrivateOutput,
        incomplete_eof: bool,
    ) -> None:
        """Capture incomplete pipes before settling the failed command."""
        if incomplete_eof:
            incomplete_streams = {
                channel: stream
                for channel, stream in (("stdout", output), ("stderr", errors))
                if record[channel + "_eof"] is False
            }
            if incomplete_streams:
                self.census.record(record, incomplete_streams)
        try:
            self.setup.supervisor.close()
        except (OSError, RuntimeError, ExceptionGroup) as cleanup_error:
            error.add_note("Owned child cleanup also failed: " + str(cleanup_error))
            record["cleanup_failure"] = failure(cleanup_error)

    def _start_command(  # noqa: PLR0913 - borrow the operation's shared capture and resource owners.
        self,
        argv: Sequence[str],
        *,
        app: bool,
        env: Mapping[str, str],
        sinks: ExitStack,
        captures: list[_CommandCapture],
        leader_pid: int | None = None,
    ) -> _CommandCapture:
        command = self.setup.app_argv(argv) if app else list(argv)
        with ExitStack() as writers:
            output, writer = PrivateOutput.open_pipe()
            writers.callback(os.close, writer)
            sinks.callback(output.close)
            errors, error_writer = PrivateOutput.open_pipe()
            writers.callback(os.close, error_writer)
            sinks.callback(errors.close)
            record: dict[str, object] = {
                "operation": self.setup.evidence.active,
                "argv": command,
                "clock": "time.monotonic",
                "app": app,
                "pid": None,
                "start": None,
                "output_wait_seconds": 1,
            }
            if leader_pid is not None:
                record["natural_wait_for_pid"] = leader_pid
            self.setup.children.append(record)
            if self.setup.evidence.command_records is not None:
                self.setup.evidence.command_records.append(record)
            capture = _CommandCapture(
                argv=command, output=output, errors=errors, record=record
            )
            captures.append(capture)
            previous_umask = os.umask(APP_UMASK)
            try:
                child = self.setup.supervisor.spawn(
                    command=command, env=env, stdout=writer, stderr=error_writer
                )
                capture.child = child
                record["pid"] = child.pid
            finally:
                os.umask(previous_umask)
        parent, start = unreaped_child_identity(child)
        record.update(parent=parent, start=start)
        return capture

    def _wait_command(
        self, capture: _CommandCapture, *, timeout: float, deadline: float | None
    ) -> int:
        child = capture.child
        if child is None:
            message = "Cannot wait for an unstarted system command"
            raise RuntimeError(message)
        entered = time.monotonic()
        limit = timeout if deadline is None else max(0.0, deadline - entered)
        wait: dict[str, object] = {
            "owner": "ProcessSupervisor.wait_child",
            "entered_monotonic": entered,
            "timeout_seconds": limit,
        }
        if deadline is None:
            wait["deadline_not_before_monotonic"] = entered + timeout
        else:
            wait["deadline_monotonic"] = deadline
        capture.record["wait"] = wait
        try:
            status = self.setup.supervisor.wait_child(child, timeout=limit)
        finally:
            completed = time.monotonic()
            wait["completed_monotonic"] = completed
        if deadline is not None and completed >= deadline:
            raise subprocess.TimeoutExpired(capture.argv, timeout)
        return status

    def _command_streams(
        self, capture: _CommandCapture, *, deadline: float | None
    ) -> tuple[bytes | None, bytes | None]:
        self.setup.check_cancelled()
        stdout = _complete_command_stream(
            sink=capture.output,
            record=capture.record,
            channel="stdout",
            deadline=deadline,
        )
        self.setup.check_cancelled()
        stderr = _complete_command_stream(
            sink=capture.errors,
            record=capture.record,
            channel="stderr",
            deadline=deadline,
        )
        self.setup.check_cancelled()
        return stdout, stderr

    def _natural_wait(  # noqa: PLR0913 - share the leader's credentials, clock and capture lifetimes.
        self,
        argv: Sequence[str],
        *,
        env: Mapping[str, str],
        timeout: float,
        deadline: float,
        sinks: ExitStack,
        captures: list[_CommandCapture],
    ) -> Exception | None:
        leader = captures[0]
        pipes = {
            "stdout": _poll_command_reader(leader.output),
            "stderr": _poll_command_reader(leader.errors),
        }
        closed = all(pipe.get("hangup") is True for pipe in pipes.values())
        natural: dict[str, object] = {
            "status": "not-needed" if closed else "required",
            "sampled_monotonic": time.monotonic(),
            "pipes": pipes,
        }
        leader.record["natural_wait"] = natural
        if closed:
            return None
        try:
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(argv, timeout)
            waiter = self._start_command(
                argv=argv,
                app=leader.record["app"] is True,
                env=env,
                sinks=sinks,
                captures=captures,
                leader_pid=leader.child.pid if leader.child is not None else None,
            )
            status = self._wait_command(
                capture=waiter, timeout=timeout, deadline=deadline
            )
            stdout, stderr = self._command_streams(waiter, deadline=deadline)
            if status:
                raise subprocess.CalledProcessError(
                    returncode=status, cmd=waiter.argv, output=stdout, stderr=stderr
                )
            if stdout is None or stderr is None:
                message = (
                    "System natural waiter output did not reach complete bounded EOF"
                )
                raise RuntimeError(message)  # noqa: TRY301
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            record = captures[-1].record if captures[-1] is not leader else natural
            record["original_failure"] = failure(error)
            return error
        finally:
            if captures[-1] is not leader:
                captures[-1].snapshot(self.setup.supervisor)
        return None

    def command(
        self,
        argv: Sequence[str],
        *,
        app: bool = False,
        environment: Mapping[str, str] | None = None,
        timeout: float = 60,
        natural_wait_argv: Sequence[str] | None = None,
    ) -> subprocess.CompletedProcess[bytes]:
        """Run fixed installed argv with owned process groups and bounded output.

        Application commands retain production setpriv, groups, umask and
        no-new-privs. Child receipts describe the original completion/refusal;
        their separate settled record describes facts after owned cleanup.

        Args:
            argv: Fixed command selected by the test scenario.
            app: Run under the device-free application's credentials.
            environment: Exact command environment, or the setup environment.
            timeout: Leader wait in seconds, or the complete original command
                budget when the scenario declares a natural waiter.
            natural_wait_argv: Optional separate waiter under the same credentials
                and environment. Run it once after leader exit if the kernel has
                not proved writer closure, before deciding the original pipe EOF.
        """
        self.setup.check_cancelled()
        deadline = None
        if natural_wait_argv is not None:
            if not math.isfinite(timeout) or timeout < 0:
                message = "Natural command timeout must be finite and nonnegative"
                raise ValueError(message)
            deadline = time.monotonic() + timeout
        env = dict(self.setup.environment if environment is None else environment)
        captures: list[_CommandCapture] = []
        incomplete_eof = False
        with ExitStack() as sinks:
            try:
                leader = self._start_command(
                    argv=argv, app=app, env=env, sinks=sinks, captures=captures
                )
                status = self._wait_command(
                    capture=leader, timeout=timeout, deadline=deadline
                )
                wait_failure = None
                if deadline is not None and natural_wait_argv is not None:
                    wait_failure = self._natural_wait(
                        argv=natural_wait_argv,
                        env=env,
                        timeout=timeout,
                        deadline=deadline,
                        sinks=sinks,
                        captures=captures,
                    )
                stdout, stderr = self._command_streams(leader, deadline=deadline)
                incomplete_eof = stdout is None or stderr is None
                if wait_failure is not None:
                    raise wait_failure
                if stdout is None or stderr is None:
                    message = "System child output did not reach complete bounded EOF"
                    raise RuntimeError(message)  # noqa: TRY301 - settle before propagating EOF failure.
                return subprocess.CompletedProcess(
                    args=leader.argv, returncode=status, stdout=stdout, stderr=stderr
                )
            except (
                OSError,
                RuntimeError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                if captures:
                    leader = captures[0]
                    leader.snapshot(self.setup.supervisor)
                    leader.record["original_failure"] = failure(error)
                    self._finish_failed_command(
                        record=leader.record,
                        error=error,
                        output=leader.output,
                        errors=leader.errors,
                        incomplete_eof=incomplete_eof,
                    )
                raise
            finally:
                for capture in captures:
                    if "observed_monotonic" not in capture.record:
                        capture.snapshot(self.setup.supervisor)
                    capture.settle()
