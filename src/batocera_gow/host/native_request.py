"""Bound one native control exchange through the existing owned subreaper."""

import os
import selectors
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from batocera_gow.host.native_remote import NativeError
from batocera_gow.host.qualification_process import OwnedCommand

SAMPLE_BYTES = 65536
MAX_REQUEST_BYTES = 24 * 1024**2
MAX_RESPONSE_BYTES = 384 * 1024**2
MAX_RECOVERY_TIMEOUT_SECONDS = 120


@runtime_checkable
class _RecoveryTransport(Protocol):
    """Transport that accepts a shared absolute recovery deadline."""

    def request_before(
        self, value: dict[str, object], deadline: "RecoveryDeadline"
    ) -> dict[str, object]:
        """Return the response only after bounded settlement."""
        ...


@dataclass(frozen=True)
class RecoveryDeadline:
    """One interrupted-cleanup deadline in the host monotonic clock domain."""

    expires_at: float

    def remaining(self, now: float | None = None) -> float:
        """Return time left in seconds, or refuse work after expiry."""
        remaining = self.expires_at - (time.monotonic() if now is None else now)
        if remaining <= 0:
            message = "SSH cleanup recovery deadline expired"
            raise TimeoutError(message)
        return remaining

    def helper_timeout(self) -> float:
        """Leave separate time for the reply and local supervisor settlement."""
        remaining = self.remaining()
        return remaining - _settlement_reserve(remaining) - min(0.5, remaining / 4)

    def request(self, transport: object, value: dict[str, object]) -> dict[str, object]:
        """Only dispatch via a transport that bounds exit and settlement."""
        if not isinstance(transport, _RecoveryTransport):
            message = "SSH cleanup recovery requires bounded transport settlement"
            raise NativeError(message)
        return transport.request_before(value, self)


def _settlement_reserve(remaining: float) -> float:
    # OwnedCommand allows two seconds for each escalation, TERM then KILL.
    # Short budgets keep part of the remaining time available for the request.
    return min(4.5, remaining / 2)


@dataclass(frozen=True)
class Exchange:
    """Original protocol bytes with independent exit/EOF/settlement facts."""

    stdout: bytes
    stderr: bytes
    facts: dict[str, object]


class RequestError(NativeError):
    """A failed private exchange retaining its bounded original output and cause."""

    def __init__(
        self,
        message: str,
        exchange: Exchange,
        original: dict[str, object] | None = None,
    ) -> None:
        """Keep transport facts separate from the remote operation's error."""
        super().__init__(message)
        transport = {
            **exchange.facts,
            "control_lost": exchange.facts.get("control_lost") is True
            or any(
                exchange.facts.get(key) is not True
                for key in (
                    "payload_received",
                    "exit_observed",
                    "stdout_eof",
                    "stderr_eof",
                    "settled",
                )
            )
            or exchange.facts.get("returncode") not in (0, 1),
        }
        self.exchange = exchange
        self.facts = {"transport": transport, "original_failure": original}


def sample(payload: bytes) -> bytes:
    """Retain head and tail without inventing complete output after clipping."""
    half = SAMPLE_BYTES // 2
    return payload if len(payload) <= SAMPLE_BYTES else payload[:half] + payload[-half:]


class _ExchangeIO:
    """Own the sole nonblocking pipe readers and bounded exchange buffers."""

    def __init__(
        self,
        owned: OwnedCommand,
        payload: bytes,
        deadline: float,
        max_response_bytes: int,
        facts: dict[str, object],
    ) -> None:
        self.owned = owned
        self.payload = payload
        self.deadline = deadline
        self.max_response_bytes = max_response_bytes
        self.facts = facts
        self.stdout = bytearray()
        self.stderr = bytearray()
        self.stderr_total = 0
        self.written = 0

    def _register(self, ready: selectors.BaseSelector) -> None:
        for stream, role, events in (
            (self.owned.stdin, "stdin", selectors.EVENT_WRITE),
            (self.owned.stdout, "stdout", selectors.EVENT_READ),
            (self.owned.stderr, "stderr", selectors.EVENT_READ),
        ):
            if stream is None:
                message = "Owned native protocol pipe is absent"
                raise NativeError(message)
            os.set_blocking(stream.fileno(), False)
            ready.register(fileobj=stream, events=events, data=role)

    def _write(self, key: selectors.SelectorKey, ready: selectors.BaseSelector) -> None:
        if self.written == len(self.payload):
            ready.unregister(key.fileobj)
            if self.owned.stdin is not None:
                self.owned.stdin.close()
            return
        try:
            self.written += os.write(
                key.fd, self.payload[self.written : self.written + 65536]
            )
        except BlockingIOError:
            return

    def _append_stdout(self, chunk: bytes) -> None:
        if len(self.stdout) + len(chunk) > self.max_response_bytes:
            self.stdout.extend(chunk)
            message = "Control response exceeds its finite byte bound"
            raise NativeError(message)
        self.stdout.extend(chunk)

    def _read(self, key: selectors.SelectorKey, ready: selectors.BaseSelector) -> None:
        try:
            chunk = os.read(key.fd, 65536)
        except BlockingIOError:
            return
        if not chunk:
            ready.unregister(key.fileobj)
            self.facts[str(key.data) + "_eof"] = True
        elif key.data == "stdout":
            self._append_stdout(chunk)
        else:
            self.stderr_total += len(chunk)
            self.stderr.extend(chunk)
            if len(self.stderr) > SAMPLE_BYTES:
                del self.stderr[SAMPLE_BYTES // 2 : -SAMPLE_BYTES // 2]

    def run(self, *, recovery: bool) -> None:
        """Drain until actual pipe EOF, then observe the original child's exit."""
        returncode: int | None = None
        with selectors.DefaultSelector() as ready:
            self._register(ready)
            while ready.get_map():
                remaining = self.deadline - time.monotonic()
                if remaining <= 0:
                    self.facts["timed_out"] = True
                    message = "Native control exchange deadline expired"
                    raise TimeoutError(message)
                for key, _events in ready.select(min(remaining, 0.05)):
                    if key.data == "stdin":
                        self._write(key, ready)
                    else:
                        self._read(key, ready)
                returncode = self.owned.poll()
                if returncode is not None:
                    self.facts.update(exit_observed=True, returncode=returncode)
            if returncode is None:
                returncode = self.owned.wait(
                    timeout=max(
                        0 if recovery else 0.001, self.deadline - time.monotonic()
                    )
                )
                self.facts.update(exit_observed=True, returncode=returncode)


# Existing callers require independent protocol, deadline and execution inputs.
def exchange(  # noqa: PLR0913
    command: Sequence[str],
    payload: bytes,
    *,
    timeout: float,
    cwd: Path | None = None,
    environment: Mapping[str, str] | None = None,
    max_response_bytes: int = MAX_RESPONSE_BYTES,
    recovery_deadline: RecoveryDeadline | None = None,
) -> Exchange:
    """Own one actual child, sole pipe readers and bounded descendant cleanup.

    JSON-looking stdout does not establish exit, EOF or descendant settlement.
    Ordinary cleanup stays independent after transport timeout. Explicit SSH
    recovery reserves part of its absolute limit for owned settlement instead.
    """
    if len(payload) > MAX_REQUEST_BYTES:
        message = "Native control request exceeds its finite byte bound"
        raise NativeError(message)
    if (
        type(max_response_bytes) is not int
        or not 0 < max_response_bytes <= MAX_RESPONSE_BYTES
    ):
        message = "Invalid finite control response bound"
        raise NativeError(message)
    started = time.monotonic()
    deadline = started + timeout
    if recovery_deadline is not None:
        remaining = recovery_deadline.remaining(started)
        deadline = min(
            deadline, recovery_deadline.expires_at - _settlement_reserve(remaining)
        )
    owned = OwnedCommand(
        command=command, input_pipe=True, cwd=cwd, environment=environment
    )
    facts: dict[str, object] = {
        "clock_domain": "host-monotonic",
        "started": started,
        "deadline": deadline,
        "payload_received": False,
        "supervisor_role": {"pid": owned.process.pid},
        "stdout_eof": False,
        "stderr_eof": False,
        "exit_observed": False,
        "settled": False,
        "timed_out": False,
    }
    if recovery_deadline is not None:
        facts["settlement_deadline"] = recovery_deadline.expires_at
    pipes = _ExchangeIO(
        owned=owned,
        payload=payload,
        deadline=deadline,
        max_response_bytes=max_response_bytes,
        facts=facts,
    )
    failure: BaseException | None = None
    try:
        pipes.run(recovery=recovery_deadline is not None)
    except (OSError, NativeError, ValueError, subprocess.SubprocessError) as error:
        failure = error
        facts["failure"] = {
            "class": type(error).__name__,
            "message": str(error),
            "errno": error.errno if isinstance(error, OSError) else None,
        }
        if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)):
            facts["timed_out"] = True
    finally:
        settlement = owned.settle(
            timeout=5
            if recovery_deadline is None
            else max(0, recovery_deadline.expires_at - time.monotonic())
        )
        facts["settlement"] = settlement
        facts["settled"] = (
            settlement.get("cleanup_complete") is True
            and settlement.get("supervisor_exit") == 0
        )
        facts["stdout_bytes"] = len(pipes.stdout)
        facts["stderr_bytes"] = pipes.stderr_total
        facts["stderr_truncated"] = pipes.stderr_total > SAMPLE_BYTES
    if (
        recovery_deadline is not None
        and failure is None
        and time.monotonic() >= recovery_deadline.expires_at
    ):
        facts["timed_out"] = True
        message = "SSH cleanup recovery deadline expired"
        failure = TimeoutError(message)
    result = Exchange(
        stdout=bytes(pipes.stdout), stderr=bytes(pipes.stderr), facts=facts
    )
    if failure is not None or facts["settled"] is not True:
        retained = Exchange(
            stdout=sample(result.stdout),
            stderr=result.stderr,
            facts={**facts, "stdout_truncated": len(result.stdout) > SAMPLE_BYTES},
        )
        message = "Native control exchange did not settle completely"
        raise RequestError(message, retained) from failure
    return result
