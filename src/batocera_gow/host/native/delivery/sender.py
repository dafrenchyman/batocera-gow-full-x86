"""Bounded save/compression pump with sole pipe and child-lifetime ownership."""

import base64
import json
import os
import select
import subprocess
import time
import zlib
from collections.abc import Sequence
from typing import IO

from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.delivery.archive import (
    ImageArchive,
    image_byte_limit,
    image_entry_limit,
)
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.qualification.process import OwnedCommand, ProcessBoundaryError

MAX_IMAGE_BYTES = 32 * 1024**3
_SAMPLE_BYTES = 65536
_BUFFER_BYTES = 1024**2
_TRANSFER_SECONDS = 900
_SETTLEMENT_POLL_SECONDS = 0.05
_SAVE_LOAD_SECONDS = 600


class _Delivery:
    """Own the compression pump, sole pipe readers and both child lifetimes."""

    def __init__(self, timeout: float, control_prefix: bytes) -> None:
        started = time.monotonic()
        self.started_ns: int = time.monotonic_ns()
        self.deadline: float = started + min(number(timeout), _TRANSFER_SECONDS)
        self.save_deadline: float = min(self.deadline, started + _SAVE_LOAD_SECONDS)
        self.timing: dict[str, object] = {
            "clock_domain": "host-monotonic",
            "started_at": started,
            "save_deadline": self.save_deadline,
            "transfer_deadline": self.deadline,
        }
        self.stage_ns: dict[str, int] = {
            "save_read_wait": 0,
            "ssh_write_wait_gated_save": 0,
            "ssh_write_wait_after_save_eof": 0,
            "save_or_ssh_wait": 0,
            "settlement_wait": 0,
            "parse": 0,
            "gzip": 0,
        }
        self.facts: dict[str, object] = {
            "operation": "save-compress-ssh-load",
            "raw_bytes": 0,
            "wire_bytes": 0,
            "timing": self.timing,
            "stage_ns": self.stage_ns,
            "terminal_phase": "open",
        }
        self.children: dict[str, OwnedCommand] = {}
        self.streams: dict[int, tuple[str, bytearray]] = {}
        self.compressor = zlib.compressobj(level=1, wbits=31)
        self.pending: bytearray = bytearray()
        self.header_remaining: int = 0
        self.pending_peak: int = 0
        self.control_prefix = control_prefix
        self.wire_sent: int = 0
        self.raw: int = 0
        self.wire: int = 0
        self.source_eof: bool = False
        self.byte_limit = MAX_IMAGE_BYTES
        self.archive: ImageArchive | None = None

    def _open(
        self,
        producer: Sequence[str],
        receiver: Sequence[str],
        request: dict[str, object],
    ) -> tuple[OwnedCommand, OwnedCommand, IO[bytes], int]:
        self.byte_limit = image_byte_limit(
            request.get("image_byte_limit", MAX_IMAGE_BYTES), ceiling=MAX_IMAGE_BYTES
        )
        self.facts["byte_limit"] = self.byte_limit
        layers = sequence(
            record(record(request.get("image_identity")).get("RootFS")).get("Layers")
        )
        self.archive = ImageArchive(
            layer_count=len(layers),
            entry_limit=image_entry_limit(request.get("image_entry_limit", 262144)),
            byte_limit=self.byte_limit,
            expected_layers=tuple(text(value) for value in layers),
        )
        sink = OwnedCommand(receiver, input_pipe=True)
        self.children["ssh"] = sink
        source = OwnedCommand(producer, input_pipe=False)
        self.children["save"] = source
        if (
            sink.stdin is None
            or sink.stdout is None
            or sink.stderr is None
            or source.stdout is None
            or source.stderr is None
        ):
            message = "Native delivery pipes unavailable"
            raise NativeError(message)
        for pipe in (
            sink.stdin,
            sink.stdout,
            sink.stderr,
            source.stdout,
            source.stderr,
        ):
            os.set_blocking(pipe.fileno(), False)
        self.streams = {
            sink.stdout.fileno(): ("ssh_stdout", bytearray()),
            sink.stderr.fileno(): ("ssh_stderr", bytearray()),
            source.stderr.fileno(): ("save_stderr", bytearray()),
        }
        header = dict(request)
        header["timeout"] = min(_SAVE_LOAD_SECONDS, self.deadline - time.monotonic())
        header_bytes = json.dumps(header, separators=(",", ":")).encode()
        self.pending = bytearray(
            self.control_prefix
            + b"GOWIMG1\n"
            + len(header_bytes).to_bytes(4, "big")
            + header_bytes
        )
        if len(self.pending) > _BUFFER_BYTES:
            message = "Native image request header exceeded limit"
            raise NativeError(message)
        self.header_remaining = len(self.pending)
        self.pending_peak = len(self.pending)
        return sink, source, sink.stdin, source.stdout.fileno()

    def _remaining(self) -> float:
        deadline = (
            self.save_deadline if "save_completed" not in self.facts else self.deadline
        )
        remaining = min(self.deadline, deadline) - time.monotonic()
        if remaining <= 0:
            message = "Native image delivery deadline expired"
            raise NativeError(message)
        return remaining

    def _compress(self, data: bytes) -> None:
        if not data:
            self.source_eof = True
            self.facts["save_stdout_eof"] = True
            self.timing["source_eof_at"] = time.monotonic()
            return
        if self.raw == 0:
            self.timing["first_source_byte_at"] = time.monotonic()
        self.raw += len(data)
        self.facts["raw_bytes"] = self.raw
        if self.raw > self.byte_limit:
            message = "Local image save exceeds bounded raw archive size"
            raise NativeError(message)
        if self.archive is None:
            message = "Image archive admission is unavailable"
            raise NativeError(message)
        self.facts["terminal_phase"] = "parse"
        started = time.monotonic_ns()
        try:
            self.archive.feed(data)
        finally:
            self.stage_ns["parse"] += time.monotonic_ns() - started
        self._encode(data)

    def _encode(self, data: bytes) -> None:
        self.facts["terminal_phase"] = "gzip"
        started = time.monotonic_ns()
        try:
            encoded = (
                self.compressor.compress(data) if data else self.compressor.flush()
            )
        finally:
            self.stage_ns["gzip"] += time.monotonic_ns() - started
        self.wire += len(encoded)
        self.facts["wire_bytes"] = self.wire
        if self.wire > self.byte_limit:
            message = "Compressed native image byte limit exceeded"
            raise NativeError(message)
        self.pending.extend(encoded)
        self.pending_peak = max(self.pending_peak, len(self.pending))

    def _output(self, descriptor: int, data: bytes) -> None:
        name, sample = self.streams[descriptor]
        limit = _BUFFER_BYTES if name == "ssh_stdout" else _SAMPLE_BYTES
        if data:
            if name == "ssh_stdout" and len(sample) + len(data) > limit:
                message = "Native image response exceeded limit"
                raise NativeError(message)
            self.facts[name + "_truncated"] = (
                self.facts.get(name + "_truncated") is True
                or len(sample) + len(data) > limit
            )
            sample.extend(data[: max(0, limit - len(sample))])
        else:
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = True
            del self.streams[descriptor]

    def _write(self, stdin: IO[bytes]) -> None:
        self.facts["terminal_phase"] = "ssh_write"
        count = os.write(stdin.fileno(), self.pending)
        header_count = min(self.header_remaining, count)
        self.header_remaining -= header_count
        self.wire_sent += count - header_count
        self.facts["wire_bytes_sent"] = self.wire_sent
        del self.pending[:count]

    def _save_completed(self, source: OwnedCommand) -> None:
        if "save_completed" in self.facts or not self.source_eof:
            return
        exit_code = source.poll()
        if exit_code is None:
            return
        completed = time.monotonic()
        if completed >= self.save_deadline:
            message = "Native image save deadline expired"
            raise NativeError(message)
        self.timing["save_completed_at"] = completed
        self.facts["save_completed"] = True
        if exit_code != 0:
            message = "Local image save failed"
            raise NativeError(message)
        if self.archive is None:
            message = "Image archive admission is unavailable"
            raise NativeError(message)
        self.facts["terminal_phase"] = "parse"
        started = time.monotonic_ns()
        try:
            self.facts["archive"] = self.archive.finish()
        finally:
            self.stage_ns["parse"] += time.monotonic_ns() - started
        # A failed sender can still cause EOF during cleanup. Until the save
        # succeeds and the archive is admitted, leave the gzip stream incomplete.
        self._encode(b"")

    def _complete_input(self, stdin: IO[bytes]) -> None:
        if not self.facts.get("save_completed") or self.pending or stdin.closed:
            return
        stdin.close()
        self.facts["stdin_closed"] = True
        self.timing["input_closed_at"] = time.monotonic()

    def _wait_stage(self, *, can_read_source: bool, can_write_ssh: bool) -> str:
        if can_read_source:
            # The ready set at wakeup cannot attribute the wait when both
            # payload branches were eligible.
            return "save_or_ssh_wait" if can_write_ssh else "save_read_wait"
        if can_write_ssh:
            return (
                "ssh_write_wait_after_save_eof"
                if self.source_eof
                else "ssh_write_wait_gated_save"
            )
        return "settlement_wait"

    def _pump(self, source: OwnedCommand, stdin: IO[bytes], source_fd: int) -> None:
        while (
            self.streams
            or not self.source_eof
            or self.pending
            or not stdin.closed
            or any(child.poll() is None for child in self.children.values())
        ):
            # Observe the owned exit before waiting for receiver output. EOF can
            # precede supervisor settlement, which is independent of SSH response.
            self._save_completed(source)
            remaining = self._remaining()
            self._complete_input(stdin)
            reads = list(self.streams)
            can_read_source = not self.source_eof and len(self.pending) < _BUFFER_BYTES
            if can_read_source:
                reads.append(source_fd)
            writes = [stdin.fileno()] if self.pending and not stdin.closed else []
            stage = self._wait_stage(
                can_read_source=can_read_source, can_write_ssh=bool(writes)
            )
            self.facts["terminal_phase"] = stage
            if not reads and not writes:
                started = time.monotonic_ns()
                try:
                    for child in self.children.values():
                        child.wait(timeout=remaining)
                finally:
                    self.stage_ns[stage] += time.monotonic_ns() - started
                break
            interval = (
                min(remaining, _SETTLEMENT_POLL_SECONDS)
                if self.source_eof and not stdin.closed
                else remaining
            )
            started = time.monotonic_ns()
            try:
                ready, writable, _ = select.select(reads, writes, [], interval)
            finally:
                self.stage_ns[stage] += time.monotonic_ns() - started
            if not ready and not writable:
                if self.source_eof and not stdin.closed:
                    continue
                message = "Native image delivery deadline expired"
                raise NativeError(message)
            for descriptor in ready:
                data = os.read(descriptor, _SAMPLE_BYTES)
                if descriptor == source_fd:
                    self._compress(data)
                else:
                    self._output(descriptor, data)
            if writable:
                self._write(stdin)
            self._save_completed(source)

    def _result(self, stdin: IO[bytes]) -> dict[str, object]:
        self.facts["terminal_phase"] = "result"
        for name, child in self.children.items():
            self.facts[name + "_exit"] = child.wait(
                timeout=max(0.001, self.deadline - time.monotonic())
            )
        if time.monotonic() >= self.deadline:
            message = "Native image delivery deadline expired"
            raise NativeError(message)
        self.facts["stdin_closed"] = stdin.closed
        if (
            not self.source_eof
            or self.pending
            or not stdin.closed
            or self.header_remaining
            or self.wire_sent != self.wire
        ):
            message = "Native image input settlement is incomplete"
            raise NativeError(message)
        if self.raw == 0:
            message = "Native image save was empty"
            raise NativeError(message)
        response = self._response()
        if "delivery_failure" in response:
            self.facts["remote_failure"] = record(response["delivery_failure"])
        if (
            self.facts.get("save_exit") != 0
            or self.facts.get("ssh_exit") != 0
            or response.get("ok") is not True
        ):
            message = "Native image delivery pipeline failed"
            raise NativeError(message)
        result = record(response.get("result"))
        self._validate_remote(record(result.get("pipeline")))
        result["local_pipeline"] = self.facts
        return result

    def _validate_remote(self, remote: dict[str, object]) -> None:
        if (
            remote.get("load_exit") != 0
            or remote.get("stdin_eof") is not True
            or remote.get("stdout_eof") is not True
            or remote.get("byte_limit") != self.byte_limit
            or remote.get("archive") != self.facts.get("archive")
            or remote.get("stderr_eof") is not True
            or remote.get("load_descendants_settled") is not True
            or remote.get("wire_bytes") != self.wire_sent
            or remote.get("raw_bytes") != self.raw
        ):
            message = "Native image receiver terminal receipt is incomplete"
            raise NativeError(message)

    def _response(self) -> dict[str, object]:
        return record(
            json.loads(
                base64.b64decode(str(self.facts.get("ssh_stdout", "")), validate=True)
            )
        )

    def _settle(self, original: BaseException | None) -> None:
        for name, sample in self.streams.values():
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = False
        failures: list[object] = []
        for child in self.children.values():
            child.request_cleanup()
        for name, child in self.children.items():
            outcome = child.settle()
            self.facts[name + "_exit"] = outcome.get("returncode")
            self.facts[name + "_descendants_settled"] = (
                outcome.get("cleanup_complete") is True
            )
            if outcome.get("cleanup_complete") is not True:
                failures.append({"process": name, **outcome})
        self.facts["cleanup_failures"] = failures
        if original is not None:
            self._retain_remote_failure()
        if failures and original is None:
            message = "Native image delivery settlement failed"
            raise ImageDeliveryError(message, self.facts)

    def _retain_remote_failure(self) -> None:
        try:
            response = self._response()
            for key, target in (
                ("delivery_failure", "remote_failure"),
                ("storage_failure", "remote_storage_failure"),
            ):
                if key in response:
                    self.facts[target] = record(response[key])
        except (NativeError, ValueError):
            return

    def run(
        self,
        producer: Sequence[str],
        receiver: Sequence[str],
        request: dict[str, object],
    ) -> dict[str, object]:
        """Preserve the primary failure while independently settling both children."""
        original: BaseException | None = None
        try:
            _, source, stdin, source_fd = self._open(
                producer=producer, receiver=receiver, request=request
            )
            self._pump(source=source, stdin=stdin, source_fd=source_fd)
            result = self._result(stdin)
        except (
            NativeError,
            OSError,
            ValueError,
            zlib.error,
            subprocess.SubprocessError,
        ) as error:
            original = error
            self.timing["failure_at"] = time.monotonic()
            self.facts["pending_bytes"] = len(self.pending)
            self.facts["header_remaining"] = self.header_remaining
            self.facts["failure"] = {
                "class": type(error).__name__,
                "message": str(error),
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if isinstance(error, ProcessBoundaryError):
                self.facts["process_failure"] = error.facts
            message = "Native image delivery failed"
            raise ImageDeliveryError(message, self.facts) from error
        else:
            return result
        finally:
            self.facts.update(
                elapsed_ns=time.monotonic_ns() - self.started_ns,
                pending_peak_bytes=self.pending_peak,
            )
            self._settle(original)


def deliver_image(
    producer: Sequence[str],
    receiver: Sequence[str],
    request: dict[str, object],
    timeout: float,
    control_prefix: bytes = b"",
) -> dict[str, object]:
    """Stream exact save bytes with bounded backpressure and independent settlement.

    The caller has already admitted storage and owns the remote pinned transfer
    state. Neither child receives a local archive pathname. Save/compression and
    remote load each have a 600-second cap inside the unchanged 900-second
    transfer ceiling. Every pipe is drained by this owner alone.
    """
    return _Delivery(timeout, control_prefix).run(
        producer=producer, receiver=receiver, request=request
    )
