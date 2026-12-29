"""Bounded native control requests and fixed isolated entry modes."""

import json
import signal
import subprocess
import sys
from io import BufferedReader
from pathlib import Path
from types import FrameType

from batocera_gow.common.records import NativeError, number, record, text
from batocera_gow.common.storage import StorageAdmissionError
from batocera_gow.host.native.delivery.errors import ImageDeliveryError
from batocera_gow.host.remote_payload.native.observations.failures import (
    LINUX_MAX_ERRNO,
    OPERATION_FAILURES,
    InspectionError,
    private_error,
)
from batocera_gow.host.remote_payload.native.storage_probe import LocalStorageProbe
from batocera_gow.host.remote_payload.native.target import Operations

_LOCAL_STORAGE_SECONDS = 15
_MAX_DEADLINE_FRAMES = 8


def _local_storage_request() -> dict[str, object]:
    data = sys.stdin.buffer.read(1024**2 + 1)
    if len(data) > 1024**2:
        message = "Local storage probe request exceeded limit"
        raise NativeError(message)
    request = record(json.loads(data))
    if number(request.get("timeout")) > _LOCAL_STORAGE_SECONDS:
        message = "Local storage probe timeout exceeded limit"
        raise NativeError(message)
    return request


def local_storage_main() -> None:
    """Serve only the bounded read-only local storage protocol."""

    def expired(_signum: int, _frame: object) -> None:
        message = "Local storage inspection deadline expired"
        raise NativeError(message)

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, _LOCAL_STORAGE_SECONDS)
    try:
        request = _local_storage_request()
        signal.setitimer(signal.ITIMER_REAL, number(request["timeout"]))
        json.dump(
            {"ok": True, "result": LocalStorageProbe(request).observe()}, sys.stdout
        )
    except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
        json.dump(
            {
                "ok": False,
                "failure": {
                    "class": type(error).__name__,
                    "message": str(error),
                    "errno": error.errno if isinstance(error, OSError) else None,
                },
            },
            sys.stdout,
        )
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def read_request() -> dict[str, object]:
    """Read bounded control JSON or the length-framed image-stream header.

    Only image framing leaves binary bytes on stdin. Read it without buffered
    read-ahead so that stream has exactly one subsequent consumer.
    """
    source = sys.stdin.buffer
    raw = source.raw if isinstance(source, BufferedReader) else source

    def exact(count: int) -> bytes:
        data = bytearray()
        while len(data) < count:
            chunk = raw.read(count - len(data))
            if not chunk:
                message = "Incomplete native image request framing"
                raise NativeError(message)
            data.extend(chunk)
        return bytes(data)

    first = exact(1)
    if first == b"G":
        if first + exact(7) != b"GOWIMG1\n":
            message = "Invalid native image request framing"
            raise NativeError(message)
        size = int.from_bytes(exact(4), "big")
        if not 0 < size <= 1024**2:
            message = "Native image request header exceeded limit"
            raise NativeError(message)
        request = record(json.loads(exact(size)))
        if request.get("action") != "image_stream":
            message = "Image framing requires the fixed image stream operation"
            raise NativeError(message)
        return request
    data = first + sys.stdin.buffer.read(24 * 1024**2)
    if len(data) > 24 * 1024**2:
        message = "Native control request exceeded limit"
        raise NativeError(message)
    return record(json.loads(data))


def main(*, local_only: bool = False) -> int:
    """Accept one private JSON request and emit one bounded private response."""
    deadline_context: dict[str, object] = {}

    def expired(_signum: int, frame: FrameType | None) -> None:
        # Retain only observed code locations, never frame locals or source text.
        frames: list[dict[str, object]] = []
        while frame is not None and len(frames) < _MAX_DEADLINE_FRAMES:
            frames.append(
                {
                    "file": Path(frame.f_code.co_filename).name[:512],
                    "function": frame.f_code.co_name[:128],
                    "line": frame.f_lineno,
                }
            )
            frame = frame.f_back
        deadline_context.update(
            interrupted_stack=frames, stack_truncated=frame is not None
        )
        msg = "Native operation deadline expired"
        raise NativeError(msg)

    request: dict[str, object] = {}
    operations: Operations | None = None
    try:
        signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, 15)
        request = read_request()
        if local_only and request.get("target_kind") != "local":
            message = "Fixed local helper requires explicit local target"
            raise NativeError(message)  # noqa: TRY301 - keep primary refusal inside JSON/deadline boundary.
        signal.signal(signal.SIGALRM, expired)
        signal.setitimer(signal.ITIMER_REAL, number(request.get("timeout")))
        operations = Operations(request)
        operations.deadline_context = deadline_context
        response = operations.dispatch()
        json.dump({"ok": True, "result": response}, sys.stdout)
    except StorageAdmissionError as error:
        json.dump({"ok": False, "storage_failure": error.facts}, sys.stdout)
        return 1
    except ImageDeliveryError as error:
        if deadline_context:
            error.facts["deadline"] = deadline_context
        json.dump({"ok": False, "delivery_failure": error.facts}, sys.stdout)
        return 1
    except InspectionError as error:
        json.dump(
            {
                "ok": False,
                "inspection_failure": error.failure,
                "private_failure": private_error(
                    operation="integrity",
                    error=error,
                    operations=operations.system_operations
                    if operations is not None
                    else None,
                ),
            },
            sys.stdout,
        )
        return 1
    except (NativeError, OSError, ValueError, subprocess.SubprocessError) as error:
        # This SSH response is private evidence, not the shareable CLI summary.
        json.dump(
            {
                "ok": False,
                "private_failure": private_error(
                    operation=text(request.get("action", "read-request")),
                    error=error,
                    operands={
                        **{
                            key: request[key]
                            for key in (
                                "case_id",
                                "container_id",
                                "image",
                                "build_id",
                                "uid",
                                "gid",
                            )
                            if key in request
                        },
                        **({"deadline": deadline_context} if deadline_context else {}),
                    },
                    operations=operations.system_operations
                    if operations is not None
                    else None,
                ),
                "operation_failure": {
                    "category": (
                        "native"
                        if isinstance(error, NativeError)
                        else "os"
                        if isinstance(error, OSError)
                        else "subprocess"
                        if isinstance(error, subprocess.SubprocessError)
                        else "value"
                    ),
                    "code": OPERATION_FAILURES.get(str(error), "unclassified"),
                    "errno": (
                        error.errno
                        if isinstance(error, OSError)
                        and type(error.errno) is int
                        and 1 <= error.errno <= LINUX_MAX_ERRNO
                        else None
                    ),
                },
                "error": (
                    "Native operation failed closed; inspect the reported phase "
                    "and owned identities."
                ),
            },
            sys.stdout,
        )
        return 1
    else:
        return 0
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


if __name__ == "__main__":
    raise SystemExit(main())
