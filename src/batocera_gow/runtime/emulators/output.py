"""Own bounded private child-output acquisition and deterministic pipe cleanup."""

import math
import os
import select
import stat
import time
from threading import Event, Lock, Thread
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from _thread import LockType

_PRIVATE_BYTE_LIMIT = 8 * 1024 * 1024
_SNAPSHOT_BYTE_LIMIT = 65536


class OutputPipe(Protocol):
    """Owned output pipe operations required by the private consumer."""

    def fileno(self) -> int:
        """Return the descriptor owned by this pipe."""
        ...

    def close(self) -> None:
        """Close the owned descriptor."""
        ...


class PrivateOutput:
    """Drain an owned child's pipe while retaining at most 8 MiB in memory.

    Excess middle bytes are discarded while a bounded tail stays available.
    Oversize, read failure and cancellation invalidate classification.
    The original bounded window remains available until close. Complete reads
    require EOF; snapshots distinguish incomplete streams explicitly.
    The caller owns process deadlines and must close this sink during cleanup.
    Raw bytes must stay private. Explicitly admitted owner-only retention belongs
    in separate diagnostic files, never public observation summaries.
    """

    def __init__(self, stream: OutputPipe) -> None:
        """Take ownership of the pipe and start its bounded background reader.

        Args:
            stream: Child output pipe whose ownership transfers to this sink.
        """
        self._stream: OutputPipe = stream
        self._buffer: bytearray = bytearray()
        self._tail: bytearray = bytearray()
        self._observed_bytes: int = 0
        self.started_monotonic: float = time.monotonic()
        self._overflow: bool = False
        self._eof: bool = False
        self._failed: bool = False
        self._failure: dict[str, object] | None = None
        self._lock: LockType = Lock()
        self._stop: Event = Event()
        self._thread: Thread = Thread(target=self._drain, daemon=True)
        try:
            self._thread.start()
        except BaseException:
            self._stream.close()
            raise

    @classmethod
    def open_pipe(cls) -> tuple["PrivateOutput", int]:
        """Start the sole reader before handing the writer to an owned child.

        The caller closes its writer immediately after spawn, including when
        spawn fails. No parent copy may keep the child's EOF open.
        """
        reader, writer = os.pipe()
        stream = os.fdopen(reader, "rb", buffering=0)
        try:
            return cls(stream), writer
        except BaseException:
            stream.close()
            os.close(writer)
            raise

    def pipe_reader_identity(self) -> tuple[int, int]:
        """Identify the owned reader without duplicating it or consuming bytes."""
        descriptor = self._stream.fileno()
        metadata = os.fstat(descriptor)
        if not stat.S_ISFIFO(metadata.st_mode):
            message = "Private output reader is not a pipe"
            raise ValueError(message)
        return descriptor, metadata.st_ino

    @property
    def retained_bytes(self) -> int:
        """Return retained size without copying or disclosing private bytes."""
        with self._lock:
            return len(self._buffer) + len(self._tail)

    def observation(self) -> dict[str, object]:
        """Expose bounded consumer state, never raw bytes or termination proof."""
        with self._lock:
            return self._observation()

    def _observation(self) -> dict[str, object]:
        """Capture consumer metadata while the caller holds the buffer lock."""
        return {
            "retained_bytes": len(self._buffer) + len(self._tail),
            "observed_bytes": self._observed_bytes,
            "reader_started_monotonic": self.started_monotonic,
            "overflow": self._overflow,
            "eof": self._eof,
            "read_failed": self._failed,
            "cancelled": self._stop.is_set(),
            "draining": self._thread.is_alive(),
        }

    def snapshot_available(self) -> tuple[bytes | None, dict[str, object]]:
        """Copy the latest available 64 KiB without waiting for the reader.

        Returns:
            Detached private bytes and metadata captured under the same lock.
            A clipped first physical line is discarded and clipping remains
            explicit even if this leaves a shorter window. Overflow, read
            failure or cancellation returns None with zero snapshot bytes.
            EOF is not required. Apart from explicitly admitted owner-only
            diagnostic retention, discard these bytes after reduction; never
            publish them or their content digest in public observations.
        """
        with self._lock:
            state = self._observation()
            start = max(0, len(self._buffer) - _SNAPSHOT_BYTE_LIMIT)
            truncated = start > 0
            available = not (self._overflow or self._failed or self._stop.is_set())
            output = None
            if available:
                if start and self._buffer[start - 1] != ord("\n"):
                    end = self._buffer.find(b"\n", start)
                    start = end + 1 if end != -1 else len(self._buffer)
                with memoryview(self._buffer) as view:
                    output = bytes(view[start:])
            state.update(
                available=available,
                snapshot_bytes=len(output) if output is not None else 0,
                truncated=truncated,
            )
            return output, state

    def snapshot_original(self) -> tuple[bytes, dict[str, object]]:
        """Retain original private bytes even when classification is unavailable."""
        with self._lock:
            half = _SNAPSHOT_BYTE_LIMIT // 2
            payload = (
                bytes(self._buffer[:half]) + bytes(self._tail)
                if self._overflow
                else bytes(self._buffer)
                if len(self._buffer) <= _SNAPSHOT_BYTE_LIMIT
                else bytes(self._buffer[:half]) + bytes(self._buffer[-half:])
            )
            state = self._observation()
            state.update(
                snapshot_bytes=len(payload),
                truncated=self._overflow or len(self._buffer) > len(payload),
                sample_scope="head-tail" if self._overflow else "observed-stream",
                omitted_bytes=self._observed_bytes - len(payload),
                original_total_unknown=self._overflow or not self._eof,
                original_failure=self._failure,
            )
            return payload, state

    def _drain(self) -> None:
        """Drain readable chunks, recording failure without exposing output."""
        try:
            descriptor = self._stream.fileno()
            while not self._stop.is_set():
                if not select.select([descriptor], [], [], 0.05)[0]:
                    continue
                chunk = os.read(descriptor, _SNAPSHOT_BYTE_LIMIT)
                if not chunk:
                    with self._lock:
                        self._eof = True
                    return
                with self._lock:
                    self._observed_bytes += len(chunk)
                    remaining = (
                        0 if self._overflow else _PRIVATE_BYTE_LIMIT - len(self._buffer)
                    )
                    if len(chunk) > remaining and not self._overflow:
                        half = _SNAPSHOT_BYTE_LIMIT // 2
                        self._tail.extend(self._buffer[-half:])
                        del self._buffer[-half:]
                        self._overflow = True
                    if self._overflow:
                        self._tail.extend(chunk)
                        del self._tail[: -(_SNAPSHOT_BYTE_LIMIT // 2)]
                    if remaining and not self._overflow:
                        self._buffer.extend(chunk[:remaining])
        except (OSError, ValueError) as error:
            with self._lock:
                self._failed = True
                self._failure = {
                    "operation": "read-owned-child-output",
                    "class": type(error).__name__,
                    "message": str(error)[:8192],
                    "errno": error.errno if isinstance(error, OSError) else None,
                }

    def read_complete(self, *, timeout: float) -> bytes | None:
        """Return complete bounded bytes only after EOF within finite seconds.

        Args:
            timeout: Positive finite seconds to wait for the reader.

        Returns:
            Private bytes, or None if completion or bounded retention failed.

        Raises:
            ValueError: If timeout is not positive and finite.
        """
        if not math.isfinite(timeout) or timeout <= 0:
            message = "Private output completion requires a finite timeout"
            raise ValueError(message)
        self._thread.join(timeout=timeout)
        with self._lock:
            if (
                self._thread.is_alive()
                or not self._eof
                or self._overflow
                or self._failed
                or self._stop.is_set()
            ):
                return None
            return bytes(self._buffer)

    def close(self) -> None:
        """Cancel draining and close the owned pipe within one second.

        Raises:
            RuntimeError: If the reader does not stop within the deadline.
        """
        with self._lock:
            self._stop.set()
        self._thread.join(timeout=1)
        if self._thread.is_alive():
            message = "Private output consumer did not stop"
            raise RuntimeError(message)
        try:
            self._stream.close()
        finally:
            with self._lock:
                self._buffer.clear()
                self._tail.clear()
