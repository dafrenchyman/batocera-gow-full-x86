"""One foreground owned provider exchange, independent of the command transport.

The sole IO thread drains the owned SSH child's pipes. It never gates input or
asks the game to stay alive. Publication/target coverage and child/EOF settlement
are independent facts, including on cancellation and malformed responses.
"""

import json
import math
import os
import selectors
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NotRequired, Protocol, TypedDict, runtime_checkable

from batocera_gow.host.native_request import MAX_REQUEST_BYTES, SAMPLE_BYTES, sample
from batocera_gow.host.qualification.process import OwnedCommand
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import (
    ProviderError,
    provider_failure,
    record,
)

_MAX_RESPONSE_BYTES = 16 * 1024**2


class ObservationResult(TypedDict):
    """Private original bytes and independently admitted transport facts."""

    exchange: dict[str, object]
    stdout: bytes
    stderr: bytes
    diagnostics: str
    proof: NotRequired[dict[str, object]]
    reduction_failure: NotRequired[dict[str, object]]


@runtime_checkable
class ProviderCommandTransport(Protocol):
    """A configured transport's checked loader command for a separate owned child."""

    def observation_command(self) -> Sequence[str]:
        """Return the same validated local/SSH loader, never an arbitrary endpoint."""
        ...

    def control_prefix(self) -> bytes:
        """Return maintained checked source framing before the observer request."""
        ...


class ProviderObservationError(ProviderError):
    """Unresolved owned settlement with original partial bytes still available."""

    def __init__(self, message: str, result: ObservationResult) -> None:
        """Retain actual partial output independently of the raised failure."""
        super().__init__(message)
        self.result: ObservationResult = result
        self.facts: dict[str, object] = result["exchange"]


class ProviderObservation:
    """Own exactly one fixed-action SSH child until independent settlement."""

    def __init__(
        self,
        *,
        command: Sequence[str],
        request: Mapping[str, object],
        deadline: float,
        cwd: Path | None = None,
        control_prefix: bytes = b"",
    ) -> None:
        """Start after allocation and before create, borrowing the host deadline."""
        if not math.isfinite(deadline) or deadline <= time.monotonic():
            message = "Provider observation deadline is unavailable or expired"
            raise ProviderError(message)
        if request.get("action") != "provider-observe":
            message = "Provider observer accepts only its fixed read-only action"
            raise ProviderError(message)
        self.payload: bytes = control_prefix + json.dumps(dict(request)).encode("utf-8")
        if len(self.payload) > MAX_REQUEST_BYTES:
            message = "Provider observation request exceeds its byte bound"
            raise ProviderError(message)
        self.deadline: float = deadline
        self.child: OwnedCommand = OwnedCommand(command, input_pipe=True, cwd=cwd)
        self.stopping: threading.Event = threading.Event()
        self.stdout: bytearray = bytearray()
        self.stderr: bytearray = bytearray()
        self.stderr_bytes: int = 0
        self.facts: dict[str, object] = {
            "operation": "provider-observe",
            "coverage": "missed",
            "started_monotonic": time.monotonic(),
            "deadline": deadline,
            "payload_received": False,
            "exit_observed": False,
            "stdout_eof": False,
            "stderr_eof": False,
            "settled": False,
            "stdout_truncated": False,
            "stderr_truncated": False,
        }
        self.thread: threading.Thread = threading.Thread(
            target=self._run, name="gow-provider-observation"
        )
        try:
            self.thread.start()
        except BaseException:
            self.child.settle(timeout=max(0.001, deadline - time.monotonic()))
            raise

    def _run(self) -> None:  # noqa: C901, PLR0912, PLR0915 - one sole-reader loop owns request, both EOFs, child exit and settlement.
        written = 0
        try:
            stdin, stdout, stderr = (
                self.child.stdin,
                self.child.stdout,
                self.child.stderr,
            )
            if stdin is None or stdout is None or stderr is None:
                message = "Provider observation pipes are unavailable"
                raise ProviderError(message)
            with selectors.DefaultSelector() as ready:
                for stream, role in (
                    (stdin, "stdin"),
                    (stdout, "stdout"),
                    (stderr, "stderr"),
                ):
                    os.set_blocking(stream.fileno(), False)
                    ready.register(
                        stream,
                        selectors.EVENT_WRITE
                        if role == "stdin"
                        else selectors.EVENT_READ,
                        role,
                    )
                while ready.get_map():
                    remaining = self.deadline - time.monotonic()
                    if remaining <= 0:
                        message = "Provider observation exceeded its original deadline"
                        raise TimeoutError(message)
                    if self.stopping.is_set():
                        self.child.request_cleanup()
                    for key, _mask in ready.select(min(0.05, remaining)):
                        role = key.data
                        descriptor = key.fd
                        if role == "stdin":
                            try:
                                written += os.write(descriptor, self.payload[written:])
                            except BrokenPipeError:
                                ready.unregister(key.fileobj)
                                stdin.close()
                                if written != len(self.payload):
                                    message = (
                                        "Provider observation request pipe closed early"
                                    )
                                    raise ProviderError(message) from None
                            if written == len(self.payload) and not stdin.closed:
                                ready.unregister(key.fileobj)
                                stdin.close()
                            continue
                        chunk = os.read(descriptor, 65536)
                        if not chunk:
                            ready.unregister(key.fileobj)
                            self.facts[str(role) + "_eof"] = True
                            continue
                        if role == "stdout":
                            if len(self.stdout) + len(chunk) > _MAX_RESPONSE_BYTES:
                                self.facts["stdout_truncated"] = True
                                message = (
                                    "Provider observation response exceeds "
                                    "its byte bound"
                                )
                                raise ProviderError(message)
                            self.stdout.extend(chunk)
                        else:
                            self.stderr_bytes += len(chunk)
                            self.stderr.extend(chunk)
                            if len(self.stderr) > SAMPLE_BYTES:
                                self.stderr[:] = sample(bytes(self.stderr))
                    code = self.child.poll()
                    if code is not None:
                        self.facts.update(exit_observed=True, returncode=code)
                code = self.child.wait(
                    timeout=max(0.001, self.deadline - time.monotonic())
                )
                self.facts.update(exit_observed=True, returncode=code)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.facts["failure"] = provider_failure("provider-owned-exchange", error)
        finally:
            self.facts["stderr_truncated"] = self.stderr_bytes > SAMPLE_BYTES
            self._drain_available()
            self.facts["acquisition_ended_monotonic"] = time.monotonic()
            self.facts["settlement_deadline_owner"] = "existing-owned-helper-cleanup"
            settled = self.child.settle()
            self.facts["settlement"] = settled
            self.facts["settled"] = settled.get("cleanup_complete") is True
            settled_code = settled.get("returncode")
            if self.facts["settled"] is True and type(settled_code) is int:
                self.facts.update(exit_observed=True, returncode=settled_code)
            self.facts["ended_monotonic"] = time.monotonic()

    def _drain_available(self) -> None:
        """Retain already buffered original bytes before withdrawing owned pipes."""
        for stream, role in (
            (self.child.stdout, "stdout"),
            (self.child.stderr, "stderr"),
        ):
            if stream is None:
                continue
            try:
                os.set_blocking(stream.fileno(), False)
                chunk = os.read(stream.fileno(), SAMPLE_BYTES)
            except BlockingIOError:
                continue
            except OSError as error:
                self.facts.setdefault(
                    "drain_failure", provider_failure("provider-final-drain", error)
                )
                self.facts.setdefault("failure", self.facts["drain_failure"])
                continue
            if not chunk:
                self.facts[role + "_eof"] = True
            elif role == "stdout":
                remaining = _MAX_RESPONSE_BYTES - len(self.stdout)
                self.stdout.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    self.facts["stdout_truncated"] = True
            else:
                self.stderr_bytes += len(chunk)
                self.stderr.extend(chunk)
                self.stderr[:] = sample(bytes(self.stderr))
        self.facts["stderr_truncated"] = self.stderr_bytes > SAMPLE_BYTES

    def limit_deadline(self, deadline: float) -> None:
        """Only tighten to the owning host scenario's existing monotonic cap."""
        if not math.isfinite(deadline):
            message = "Provider owning scenario clock is invalid"
            raise ProviderError(message)
        self.deadline = min(self.deadline, deadline)
        self.facts["deadline"] = self.deadline
        self.facts["deadline_owner"] = "original-host-scenario"

    def _snapshot(self) -> ObservationResult:
        return {
            "exchange": dict(self.facts),
            "stdout": bytes(self.stdout),
            "stderr": bytes(self.stderr),
            "diagnostics": "failed",
        }

    def finish(
        self, *, abort: bool = False, cleanup_timeout: float = 0
    ) -> ObservationResult:
        """Settle within the original deadline and retain private original bytes.

        ``abort`` withdraws only this observer child's ownership capability. It
        never signals the game. A ready or exited observer is not target proof.
        """
        if abort:
            self.stopping.set()
            self.child.request_cleanup()
        self.thread.join(
            timeout=min(5.0, max(0.0, cleanup_timeout))
            if abort
            else max(0.0, self.deadline - time.monotonic())
        )
        if self.thread.is_alive():
            self.stopping.set()
            self.child.request_cleanup()
            message = "Provider observer settlement is unresolved"
            raise ProviderObservationError(message, self._snapshot())
        acquired = self.facts.get("acquisition_ended_monotonic")
        if isinstance(acquired, (int, float)) and acquired > self.deadline:
            self.facts.setdefault(
                "failure",
                {
                    "operation": "provider-observer-deadline",
                    "class": "TimeoutError",
                    "deadline": self.deadline,
                    "observed": acquired,
                },
            )
        result = self._snapshot()
        try:
            envelope = record(json.loads(self.stdout))
            self.facts["payload_received"] = True
            result["exchange"] = dict(self.facts)
            proof = record(envelope.get("result"))
            result["proof"] = proof
            self.facts["coverage"] = proof.get("coverage", "unavailable")
            result["exchange"] = dict(self.facts)
            if (
                envelope.get("ok") is not True
                or self.facts.get("returncode") != 0
                or self.facts.get("stdout_eof") is not True
                or self.facts.get("stderr_eof") is not True
                or self.facts.get("settled") is not True
                or self.facts.get("stdout_truncated") is True
                or "failure" in self.facts
                or "drain_failure" in self.facts
            ):
                result["diagnostics"] = "failed"
            else:
                result["diagnostics"] = (
                    "passed"
                    if proof.get("status") == "complete"
                    and proof.get("coverage") == "observed"
                    else "failed"
                )
        except (ProviderError, ValueError) as error:
            result["diagnostics"] = "failed"
            result["reduction_failure"] = {
                "class": type(error).__name__,
                "message": str(error),
            }
        return result
