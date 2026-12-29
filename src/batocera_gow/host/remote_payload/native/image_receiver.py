"""One checked image receiver owns the stream, Docker child and terminal receipt."""

import base64
import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import time
import zlib
from typing import IO, Protocol

from batocera_gow.common.files import identity, open_directory, read_at, write_at
from batocera_gow.common.images import image_identity
from batocera_gow.common.records import NativeError, record, sequence, text, text_number
from batocera_gow.host.native.delivery.archive import (
    PARSER_MEMORY_BYTES,
    ImageArchive,
    image_byte_limit,
    image_entry_limit,
)
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.qualification.process import OwnedCommand, ProcessBoundaryError
from batocera_gow.host.remote_payload.native.state import OwnedState

MAX_IMAGE_BYTES = 32 * 1024**3
IMAGE_BUFFER_BYTES = 1024**2
MAX_TRANSPORT_STDERR_BYTES = 65536
_IMAGE_STREAM_ENTERED = "image-stream-entered.json"
_IMAGE_STREAM_SETTLED = "image-stream-settled.json"
_IMAGE_STREAM_SETTLED_BYTES = 512 * 1024


class ReceiverContext(Protocol):
    """Borrow original target admission and its unchanged absolute deadline."""

    request: dict[str, object]
    deadline_context: dict[str, object]

    def remaining(self) -> float:
        """Return the original invocation's remaining budget."""
        ...

    def image_storage(self) -> dict[str, object]:
        """Admit the receiver's actual consuming storage before entry."""
        ...

    def verified_image(self) -> dict[str, object]:
        """Inspect the selected immutable loaded image."""
        ...


def _stream_checkpoint(
    state: OwnedState, pin: dict[str, object], name: str, value: dict[str, object]
) -> None:
    """Publish entered/settled facts under the pinned root-owned control owner."""
    home = state.checked(pin)
    os.close(home)
    control = open_directory(state.path / ".native-control")
    try:
        if identity(os.fstat(control)) != pin.get("control"):
            message = "Image transfer control identity changed"
            raise NativeError(message)
        data = json.dumps(value).encode("utf-8")
        if len(data) > _IMAGE_STREAM_SETTLED_BYTES:
            message = "Image transfer checkpoint exceeded its evidence bound"
            raise NativeError(message)
        write_at(directory=control, name=name, data=data)
        os.fsync(control)
    finally:
        os.close(control)


def _read_stream_settlement(
    state: OwnedState, pin: dict[str, object]
) -> dict[str, object] | None:
    """Distinguish never entered from missing or mismatched settlement proof."""
    control = open_directory(state.path / ".native-control")
    try:
        if identity(os.fstat(control)) != pin.get("control"):
            message = "Image transfer control identity changed"
            raise NativeError(message)
        owner = (os.geteuid(), os.getegid())
        try:
            entered = record(
                json.loads(
                    read_at(
                        directory=control,
                        name=_IMAGE_STREAM_ENTERED,
                        maximum=16384,
                        owner=owner,
                    )
                )
            )
        except FileNotFoundError:
            return None
        try:
            settled = record(
                json.loads(
                    read_at(
                        directory=control,
                        name=_IMAGE_STREAM_SETTLED,
                        maximum=_IMAGE_STREAM_SETTLED_BYTES,
                        owner=owner,
                    )
                )
            )
        except FileNotFoundError as error:
            message = "Remote image load settlement is unknown; retain owned state"
            raise NativeError(message) from error
        if settled.get("entered") != entered:
            message = "Remote image load settlement is unresolved; retain owned state"
            raise NativeError(message)
        return settled
    finally:
        os.close(control)


def stream_receipt(
    state: OwnedState, pin: dict[str, object], image: object
) -> dict[str, object]:
    """Read private terminal facts for the pinned stream without removing it."""
    settled = _read_stream_settlement(state, pin)
    if settled is None:
        return {"entered": False}
    if settled["entered"] != {
        "case_id": state.run_id,
        "image": image,
        "home": pin.get("home"),
    }:
        message = "Image stream receipt identity changed"
        raise NativeError(message)
    return {
        "settled": settled.get("settled"),
        "child_created": settled.get("child_created"),
        "receiver": record(settled.get("receiver")),
    }


class _ImageLoad:
    """Own one receiver's decompression, pipe drainage and settled checkpoint."""

    def __init__(self, operations: ReceiverContext) -> None:
        self.operations: ReceiverContext = operations
        self.started_ns: int = time.monotonic_ns()
        self.stage_ns: dict[str, int] = {
            "input_wait": 0,
            "load_write_wait": 0,
            "settlement_wait": 0,
            "decode": 0,
            "validate": 0,
        }
        self.facts: dict[str, object] = {
            "operation": "ssh-load",
            "wire_bytes": 0,
            "raw_bytes": 0,
            "stage_ns": self.stage_ns,
            "terminal_phase": "open",
            "stdin_eof": False,
            "stdin_closed": False,
        }
        self.child: OwnedCommand | None = None
        self.outputs: dict[int, tuple[str, bytearray]] = {}
        self.pending: bytearray = bytearray()
        self.pending_peak: int = 0
        self.load_written: int = 0
        self.decompressor = zlib.decompressobj(wbits=31)
        self.eof: bool = False
        self.wire: int = 0
        self.raw: int = 0
        self.byte_limit = MAX_IMAGE_BYTES
        self.archive: ImageArchive | None = None

    def _open(self) -> tuple[OwnedCommand, IO[bytes], int]:
        phases = record(self.operations.request.get("storage_phases"))
        load_state = record(record(phases.get("load")).get("state"))
        if text_number(load_state.get("memory_bytes", 0)) < PARSER_MEMORY_BYTES:
            message = "Image archive parser memory has not been admitted"
            raise NativeError(message)
        self.byte_limit = image_byte_limit(
            self.operations.request.get("image_byte_limit", MAX_IMAGE_BYTES),
            ceiling=MAX_IMAGE_BYTES,
        )
        layers = sequence(
            record(
                record(self.operations.request.get("image_identity")).get("RootFS")
            ).get("Layers")
        )
        self.archive = ImageArchive(
            layer_count=len(layers),
            entry_limit=image_entry_limit(
                self.operations.request.get("image_entry_limit", 262144)
            ),
            byte_limit=self.byte_limit,
            expected_layers=tuple(text(value) for value in layers),
        )
        self.facts["byte_limit"] = self.byte_limit
        source_fd = sys.stdin.buffer.fileno()
        os.set_blocking(source_fd, False)
        child = OwnedCommand(["docker", "image", "load"], input_pipe=True)
        self.child = child
        if child.stdin is None or child.stdout is None or child.stderr is None:
            message = "Image load pipes unavailable"
            raise NativeError(message)
        for pipe in (child.stdin, child.stdout, child.stderr):
            os.set_blocking(pipe.fileno(), False)
        self.outputs = {
            child.stdout.fileno(): ("stdout", bytearray()),
            child.stderr.fileno(): ("stderr", bytearray()),
        }
        return child, child.stdin, source_fd

    def _output(self, descriptor: int, data: bytes) -> None:
        name, sample = self.outputs[descriptor]
        if data:
            self.facts[name + "_truncated"] = (
                self.facts.get(name + "_truncated") is True
                or len(sample) + len(data) > MAX_TRANSPORT_STDERR_BYTES
            )
            sample.extend(data[: max(0, MAX_TRANSPORT_STDERR_BYTES - len(sample))])
        else:
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = True
            del self.outputs[descriptor]

    def _write(self, stdin: IO[bytes]) -> None:
        self.facts["terminal_phase"] = "load_write"
        count = os.write(stdin.fileno(), self.pending)
        self.load_written += count
        del self.pending[:count]

    def _ready(
        self, reads: list[int], writes: list[int], stage: str
    ) -> tuple[list[int], list[int]]:
        self.facts["terminal_phase"] = stage
        remaining = self.operations.remaining()
        started = time.monotonic_ns()
        try:
            ready, writable, _ = select.select(reads, writes, [], remaining)
        finally:
            self.stage_ns[stage] += time.monotonic_ns() - started
        return ready, writable

    def _write_pending(self, stdin: IO[bytes]) -> None:
        while self.pending:
            ready, writable = self._ready(
                reads=list(self.outputs),
                writes=[stdin.fileno()],
                stage="load_write_wait",
            )
            if not ready and not writable:
                message = "Image load deadline expired"
                raise NativeError(message)
            for descriptor in ready:
                self._output(
                    descriptor, os.read(descriptor, MAX_TRANSPORT_STDERR_BYTES)
                )
            if writable:
                self._write(stdin)

    def _decompress_chunk(self, data: bytes) -> bytes:
        self.facts["terminal_phase"] = "decode"
        started = time.monotonic_ns()
        try:
            return self.decompressor.decompress(data, IMAGE_BUFFER_BYTES)
        finally:
            self.stage_ns["decode"] += time.monotonic_ns() - started

    def _decode(self, data: bytes, stdin: IO[bytes]) -> None:
        if not data:
            self.eof = True
            self.facts["stdin_eof"] = True
            if not self.decompressor.eof or not self.wire or not self.raw:
                message = "Incomplete compressed image stream"
                raise NativeError(message)
            if self.archive is None:
                message = "Image archive admission is unavailable"
                raise NativeError(message)
            self.facts["terminal_phase"] = "validate"
            started = time.monotonic_ns()
            try:
                self.facts["archive"] = self.archive.finish()
            finally:
                self.stage_ns["validate"] += time.monotonic_ns() - started
            return
        self.wire += len(data)
        self.facts["wire_bytes"] = self.wire
        if self.wire > self.byte_limit:
            message = "Image wire byte limit exceeded"
            raise NativeError(message)
        decoded = self._decompress_chunk(data)
        while True:
            self.raw += len(decoded)
            self.facts["raw_bytes"] = self.raw
            if self.raw > self.byte_limit:
                message = "Image raw byte limit exceeded"
                raise NativeError(message)
            if self.archive is None:
                message = "Image archive admission is unavailable"
                raise NativeError(message)
            self.facts["terminal_phase"] = "validate"
            started = time.monotonic_ns()
            try:
                self.archive.feed(decoded)
            finally:
                self.stage_ns["validate"] += time.monotonic_ns() - started
            self.pending.extend(decoded)
            self.pending_peak = max(self.pending_peak, len(self.pending))
            if not self.decompressor.unconsumed_tail:
                break
            self._write_pending(stdin)
            decoded = self._decompress_chunk(self.decompressor.unconsumed_tail)
        if self.decompressor.unused_data:
            message = "Trailing image stream data"
            raise NativeError(message)

    def _pump(self, child: OwnedCommand, stdin: IO[bytes], source_fd: int) -> None:
        while (
            self.outputs
            or child.poll() is None
            or not self.eof
            or self.pending
            or not stdin.closed
        ):
            reads = list(self.outputs)
            can_read_input = not self.eof and not self.pending
            if can_read_input:
                reads.append(source_fd)
            writes = [stdin.fileno()] if self.pending and not stdin.closed else []
            if not reads and not writes:
                self.facts["terminal_phase"] = "settlement_wait"
                started = time.monotonic_ns()
                try:
                    child.wait(timeout=self.operations.remaining())
                finally:
                    self.stage_ns["settlement_wait"] += time.monotonic_ns() - started
                break
            # Input is eligible only when no pending raw bytes need writing.
            stage = (
                "input_wait"
                if can_read_input
                else "load_write_wait"
                if writes
                else "settlement_wait"
            )
            ready, writable = self._ready(reads=reads, writes=writes, stage=stage)
            if not ready and not writable:
                message = "Image load deadline expired"
                raise NativeError(message)
            for descriptor in ready:
                data = os.read(descriptor, MAX_TRANSPORT_STDERR_BYTES)
                if descriptor == source_fd:
                    self._decode(data, stdin)
                else:
                    self._output(descriptor, data)
            if writable:
                self._write(stdin)
            if self.eof and not self.pending and not stdin.closed:
                stdin.close()
                self.facts["stdin_closed"] = True

    def _result(self, child: OwnedCommand) -> dict[str, object]:
        self.facts["terminal_phase"] = "load_exit"
        self.facts["load_exit"] = child.wait(timeout=self.operations.remaining())
        if self.facts["load_exit"] != 0:
            message = "Bounded image load failed"
            raise NativeError(message)
        self.facts["terminal_phase"] = "verify_identity"
        loaded = self.operations.verified_image()
        if image_identity(loaded) != record(
            self.operations.request.get("image_identity")
        ):
            message = "Loaded native image configuration or ordered layers mismatch"
            raise NativeError(message)
        self.operations.remaining()
        return {
            "image": loaded.get("Id"),
            "identity": image_identity(loaded),
            "pipeline": self.facts,
        }

    def _settle(self) -> None:
        """Record owned exit, output EOF and descendant settlement separately."""
        for name, sample in self.outputs.values():
            self.facts[name] = base64.b64encode(sample).decode("ascii")
            self.facts[name + "_eof"] = False
        if self.child is not None:
            outcome = self.child.settle()
            self.facts["load_exit"] = outcome.get("returncode")
            self.facts["load_descendants_settled"] = (
                outcome.get("cleanup_complete") is True
            )
            if outcome.get("cleanup_complete") is not True:
                self.facts["cleanup_failure"] = outcome
                if "failure" not in self.facts:
                    self.facts["terminal_phase"] = "settlement"

    def _checkpoint(
        self,
        state: OwnedState,
        pin: dict[str, object],
        entered: dict[str, object],
        original: BaseException | None,
    ) -> None:
        try:
            _stream_checkpoint(
                state=state,
                pin=pin,
                name=_IMAGE_STREAM_SETTLED,
                value={
                    "entered": entered,
                    "settled": "cleanup_failure" not in self.facts,
                    "child_created": self.child is not None,
                    "load_exit": self.facts.get("load_exit"),
                    "receiver": self.facts,
                },
            )
        except (NativeError, OSError, ValueError) as error:
            self.facts["checkpoint_failure"] = {
                "class": type(error).__name__,
                "message": str(error),
            }
            if original is None:
                message = "Native image load settlement checkpoint failed"
                raise ImageDeliveryError(message, self.facts) from error
        if original is None:
            try:
                self.operations.remaining()
            except NativeError as error:
                self.facts["failure"] = {
                    "class": type(error).__name__,
                    "message": str(error),
                }
                message = "Native image load deadline expired"
                raise ImageDeliveryError(message, self.facts) from error

    def run(
        self, state: OwnedState, pin: dict[str, object], entered: dict[str, object]
    ) -> dict[str, object]:
        """Keep original operation errors separate from settlement and publication."""
        original: BaseException | None = None
        try:
            child, stdin, source_fd = self._open()
            self._pump(child=child, stdin=stdin, source_fd=source_fd)
            result = self._result(child)
        except (
            NativeError,
            OSError,
            ValueError,
            zlib.error,
            subprocess.SubprocessError,
        ) as error:
            original = error
            self.facts["failure"] = {
                "class": type(error).__name__,
                "message": str(error),
                "errno": error.errno if isinstance(error, OSError) else None,
            }
            if isinstance(error, ProcessBoundaryError):
                self.facts["process_failure"] = error.facts
            message = "Native image load failed"
            raise ImageDeliveryError(message, self.facts) from error
        else:
            return result
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            self.facts.update(
                elapsed_ns=time.monotonic_ns() - self.started_ns,
                pending_bytes=len(self.pending),
                pending_peak_bytes=self.pending_peak,
                load_bytes_written=self.load_written,
            )
            if self.operations.deadline_context:
                self.facts["deadline"] = self.operations.deadline_context
            self._settle()
            settlement_error = None
            if original is None and "cleanup_failure" in self.facts:
                settlement_error = ImageDeliveryError(
                    "Native image load settlement failed", self.facts
                )
            self._checkpoint(
                state=state,
                pin=pin,
                entered=entered,
                original=original or settlement_error,
            )
            if settlement_error is not None:
                raise settlement_error


def receive_image(
    operations: ReceiverContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Consume one finite gzip stream into Docker without retaining an archive."""
    home = state.checked(pin)
    try:
        operations.image_storage()
        entered: dict[str, object] = {
            "case_id": state.run_id,
            "image": operations.request.get("image"),
            "home": pin.get("home"),
        }
        # Cleanup may have won the lock; the checkpoint revalidates the pin.
        fcntl.flock(home, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _stream_checkpoint(
            state=state, pin=pin, name=_IMAGE_STREAM_ENTERED, value=entered
        )
    finally:
        os.close(home)
    return _ImageLoad(operations).run(state=state, pin=pin, entered=entered)
