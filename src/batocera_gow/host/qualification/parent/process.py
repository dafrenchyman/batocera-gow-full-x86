"""Sole-reader parent command supervision and private original failures."""

import base64
import json
import os
import selectors
import subprocess
import time
from dataclasses import dataclass, field

from batocera_gow.host.qualification.parent.contracts import (
    ERROR_CHAIN_LIMIT,
    ERROR_MESSAGE_BYTES,
    QUERY_BYTES,
    SAMPLE_BYTES,
)
from batocera_gow.host.qualification.process import OwnedCommand


@dataclass(frozen=True)
class ProcessResult:
    """Bounded private bytes and independently observed process facts."""

    stdout: bytes
    stderr: bytes
    facts: dict[str, object]


def private_facts(result: ProcessResult) -> dict[str, object]:
    """Sample original bytes once and disclose when the retained stdout is clipped."""
    stdout = result.stdout
    if len(stdout) > SAMPLE_BYTES:
        stdout = stdout[: SAMPLE_BYTES // 2] + stdout[-SAMPLE_BYTES // 2 :]
    return {
        **result.facts,
        "stdout_truncated": result.facts.get("stdout_truncated") is True
        or len(result.stdout) > SAMPLE_BYTES,
        "private_output": {
            "stdout": base64.b64encode(stdout).decode("ascii"),
            "stderr": base64.b64encode(result.stderr).decode("ascii"),
        },
    }


class ParentOperationError(RuntimeError):
    """Retain private operation evidence without putting it in a public message."""

    def __init__(self, operation: str, facts: dict[str, object]) -> None:
        """Keep typed original causes on the normal exception chain."""
        super().__init__("Parent-input operation failed")
        self.operation = operation
        self.facts = facts


def failure_record(error: BaseException, *, operation: str) -> dict[str, object]:
    """Serialize bounded original errors, including implicit nested exceptions."""

    def describe(value: BaseException) -> dict[str, object]:
        message = str(value)
        operands: dict[str, object] = {}
        if isinstance(value, OSError):
            for key, path in (
                ("filename", value.filename),
                ("filename2", value.filename2),
            ):
                if path is not None:
                    operands[key] = os.fsdecode(path)[:4096]
        if isinstance(value, subprocess.CalledProcessError):
            operands.update(command=value.cmd, returncode=value.returncode)
        facts = getattr(value, "facts", None)
        return {
            "class": type(value).__name__,
            "message": message[:ERROR_MESSAGE_BYTES],
            "message_truncated": len(message) > ERROR_MESSAGE_BYTES,
            "errno": value.errno if isinstance(value, OSError) else None,
            "operation": getattr(value, "operation", operation),
            "operands": operands,
            "details": {key: item for key, item in facts.items() if key != "files"}
            if isinstance(facts, dict)
            else {},
        }

    result = describe(error)
    seen = {id(error)}
    chain: list[dict[str, object]] = []
    current = error.__cause__ or (
        error.__context__ if not error.__suppress_context__ else None
    )
    while (
        current is not None
        and len(chain) < ERROR_CHAIN_LIMIT
        and id(current) not in seen
    ):
        seen.add(id(current))
        chain.append(describe(current))
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    result.update(causes=chain, cause_chain_truncated=current is not None)
    return result


@dataclass
class _ParentPipes:
    """Keep the sole readers and their bounded observations together."""

    stdout_limit: int
    facts: dict[str, object]
    buffers: dict[str, bytearray]
    totals: dict[str, int]
    failure: Exception | None = None
    cleanup_deadline: float | None = None

    def drain(self, ready: selectors.BaseSelector, limit: float) -> None:
        """Consume ready bytes without confusing truncation with pipe EOF."""
        for key, _events in ready.select(limit):
            role = str(key.data)
            try:
                chunk = os.read(key.fd, 65536)
            except BlockingIOError:
                continue
            if not chunk:
                ready.unregister(key.fileobj)
                self.facts[role + "_eof"] = True
                continue
            self.totals[role] += len(chunk)
            buffer = self.buffers[role]
            buffer.extend(chunk)
            bound = self.stdout_limit if role == "stdout" else SAMPLE_BYTES
            if len(buffer) > bound:
                del buffer[bound // 2 : -(bound - bound // 2)]
            if (
                role == "stdout"
                and self.totals[role] > self.stdout_limit
                and self.failure is None
            ):
                self.failure = ValueError(
                    "Parent operation stdout exceeds finite bound"
                )

    def poll(self, owned: OwnedCommand) -> int | None:
        """Preserve the first observation failure while still draining owned pipes."""
        try:
            code = owned.poll()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            if self.failure is None:
                self.failure = error
            return None
        if code is not None:
            self.facts.update(exit_observed=True, returncode=code)
        return code

    def result(self) -> ProcessResult:
        """Freeze retained bytes after the owned readers and cleanup have settled."""
        for role, buffer in self.buffers.items():
            self.facts[role + "_bytes"] = self.totals[role]
            self.facts[role + "_truncated"] = self.totals[role] > len(buffer)
        return ProcessResult(
            stdout=bytes(self.buffers["stdout"]),
            stderr=bytes(self.buffers["stderr"]),
            facts=self.facts,
        )


def _register_parent_pipes(ready: selectors.BaseSelector, owned: OwnedCommand) -> None:
    for role, stream in (("stdout", owned.stdout), ("stderr", owned.stderr)):
        if stream is None:
            message = "Parent operation pipe unavailable"
            raise RuntimeError(message)
        os.set_blocking(stream.fileno(), False)
        ready.register(stream, selectors.EVENT_READ, role)


def _drain_parent(
    owned: OwnedCommand,
    *,
    capture: _ParentPipes,
    deadline: float,
) -> None:
    """Drain until original completion or the separate five-second cleanup budget."""
    with selectors.DefaultSelector() as ready:
        _register_parent_pipes(ready, owned)
        while True:
            now = time.monotonic()
            if capture.failure is None and now >= deadline:
                capture.failure = TimeoutError("Parent operation deadline expired")
                capture.facts["timed_out"] = True
            if capture.failure is not None and capture.cleanup_deadline is None:
                capture.cleanup_deadline = now + 5
                owned.request_cleanup()
            limit = (
                capture.cleanup_deadline
                if capture.cleanup_deadline is not None
                else deadline
            )
            if now >= limit:
                break
            capture.drain(ready, min(0.05, limit - now))
            code = capture.poll(owned)
            if not ready.get_map() and (
                code is not None or owned.process.poll() is not None
            ):
                break


def supervise(
    argv: list[str],
    *,
    timeout: float,
    operation: str,
    stdout_limit: int,
) -> ProcessResult:
    """Own sole pipe readers through bounded execution and descendant cleanup.

    The remote payload already packages OwnedCommand. native_request depends on
    native target operations, which is deliberately absent from this standalone payload.
    Cleanup has its own five-second budget, never more application runtime.
    """
    started = time.monotonic()
    deadline = started + timeout
    facts: dict[str, object] = {
        "operation": operation,
        "operands": {"argv": argv},
        "clock_domain": "remote-host-monotonic",
        "started": started,
        "deadline": deadline,
        "deadline_owner": operation,
        "last_entered": operation,
        "last_completed": None,
        "payload_received": False,
        "exit_observed": False,
        "stdout_eof": False,
        "stderr_eof": False,
        "settled": False,
        "timed_out": False,
    }
    capture = _ParentPipes(
        stdout_limit=stdout_limit,
        facts=facts,
        buffers={"stdout": bytearray(), "stderr": bytearray()},
        totals={"stdout": 0, "stderr": 0},
    )
    owned: OwnedCommand | None = None
    try:
        owned = OwnedCommand(argv, input_pipe=False)
        facts["supervisor_role"] = {"pid": owned.process.pid}
        _drain_parent(owned, capture=capture, deadline=deadline)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        if capture.failure is None:
            capture.failure = error
    finally:
        if owned is not None:
            settlement = owned.settle(
                timeout=max(0.001, capture.cleanup_deadline - time.monotonic())
                if capture.cleanup_deadline is not None
                else 5,
            )
            facts["settlement"] = settlement
            facts["settled"] = (
                settlement.get("cleanup_complete") is True
                and settlement.get("supervisor_exit") == 0
            )
            if type(settlement.get("returncode")) is int:
                facts.update(exit_observed=True, returncode=settlement["returncode"])
        facts["remaining"] = max(0, deadline - time.monotonic())
    if capture.failure is None and facts["settled"] is True:
        facts["last_completed"] = operation
    result = capture.result()
    if capture.failure is not None or facts["settled"] is not True:
        raise ParentOperationError(
            operation, private_facts(result)
        ) from capture.failure
    return result


def _command_result(
    docker: list[str],
    arguments: list[str],
    *,
    timeout: float,
) -> ProcessResult:
    """Retain the same sole-reader result through text or JSON interpretation."""
    operation = "docker." + ".".join(arguments[:2])
    result = supervise(
        argv=[*docker, *arguments],
        timeout=timeout,
        operation=operation,
        stdout_limit=QUERY_BYTES,
    )
    if result.facts.get("returncode") != 0:
        code = result.facts.get("returncode")
        cause = subprocess.CalledProcessError(
            returncode=code if isinstance(code, int) else 125,
            cmd=[*docker, *arguments],
        )
        raise ParentOperationError(operation, private_facts(result)) from cause
    return result


def json_command(
    docker: list[str],
    arguments: list[str],
    *,
    timeout: float = 30,
) -> object:
    """Preserve original protocol bytes when a completed Docker query is malformed."""
    result = _command_result(docker=docker, arguments=arguments, timeout=timeout)
    try:
        value: object = json.loads(result.stdout)
    except ValueError as error:
        raise ParentOperationError(
            str(result.facts["operation"]), private_facts(result)
        ) from error
    return value


def command(docker: list[str], arguments: list[str], *, timeout: float = 30) -> str:
    """Bound one Docker query and retain original operands, exit and private bytes."""
    result = _command_result(docker=docker, arguments=arguments, timeout=timeout)
    try:
        return result.stdout.decode("utf-8")
    except UnicodeError as error:
        raise ParentOperationError(
            str(result.facts["operation"]), private_facts(result)
        ) from error


@dataclass
class ParentFailures:
    """Keep the first failure distinct from later collection and cleanup errors."""

    operation: str
    original: Exception | None = None
    secondary: list[dict[str, object]] = field(default_factory=list)

    def record(self, error: Exception, *, operation: str) -> None:
        """Retain original exception identity and operation before later failures."""
        if self.original is None:
            self.original = error
            self.operation = operation
        else:
            self.secondary.append(failure_record(error, operation=operation))
