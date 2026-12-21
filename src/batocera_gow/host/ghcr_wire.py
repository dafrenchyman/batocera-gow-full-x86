"""Bounded, direct GHCR requests and the resumable attempt's boot clock."""

from __future__ import annotations

import math
import os
import re
import selectors
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from types import MappingProxyType
from typing import IO, TYPE_CHECKING, BinaryIO, Protocol
from urllib.parse import parse_qsl

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable, Mapping

    from batocera_gow.host.remote_payload.json_data import Json

RESUMABLE_REPOSITORY_PATH = "/v2/dafrenchyman/batocera-gow-stock-base"
RESUMABLE_ATTEMPT_SECONDS = 7_200
REQUEST_SECONDS = 30
EMPTY_COMMIT_SECONDS = 240
_ORIGIN = "https://ghcr.io"
_SYSTEM_PATH = f"{os.defpath}:/run/current-system/sw/bin"
_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"
_METHODS = frozenset({"GET", "HEAD", "POST", "PATCH", "PUT", "DELETE"})
_UPLOAD_METHODS = frozenset({"POST", "PATCH", "PUT"})
_REQUEST_FIELDS = frozenset(
    {"accept", "authorization", "content-length", "content-range", "content-type"}
)
_SINGLE_RESPONSE_FIELDS = frozenset(
    {
        "content-length",
        "content-range",
        "content-type",
        "docker-content-digest",
        "docker-upload-uuid",
        "location",
        "oci-chunk-min-length",
        "range",
    }
)
_WINDOW = 300
_WINDOWS = RESUMABLE_ATTEMPT_SECONDS // _WINDOW
_CHECKPOINT_RESERVE = 5.0
_CLIENT_STOP_RESERVE = 0.05
_CURL_REPORT_RESERVE = 0.15
_PENDING_WRITE_RESERVE = 1.0
_POLL_INTERVAL = 0.05
_CURL_TIMEOUT = 28
_CURL_DRAIN_FAILURES = frozenset({18, _CURL_TIMEOUT, 56})
_CURL_WRITE_OUT = (
    "%{stderr}%{size_upload} %{time_connect} %{time_appconnect} "
    "%{time_pretransfer} %{time_posttransfer} %{time_starttransfer}\n"
)
_CURL_REPORT_FIELDS = 6
_CURL_REPORT_LIMIT = 512
_CURL_COUNT = re.compile(rb"[0-9]{1,9}")
_CURL_TIME = re.compile(rb"[0-9]{1,5}\.[0-9]{6}")
_CONFIG_LIMIT = 64 * 1024
_TARGET_LIMIT = 16 * 1024
_HEADER_LIMIT = 64 * 1024
_BODY_LIMIT = 16 * 1024 * 1024
_PIPE_CHUNK = 64 * 1024
_MILLIS_PER_SECOND = 1000
_BOOT_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_BOOT_ID_PATH = Path("/proc/sys/kernel/random/boot_id")
_DIGEST = r"sha256:[0-9a-f]{64}"
_CONTENT_TARGET = re.compile(
    rf"{re.escape(RESUMABLE_REPOSITORY_PATH)}/(?:blobs/{_DIGEST}|"
    rf"manifests/(?:{_DIGEST}|[A-Za-z0-9_][A-Za-z0-9_.-]{{0,127}}))"
)
_UPLOADS = f"{RESUMABLE_REPOSITORY_PATH}/blobs/uploads/"
# GHCR opens at the OCI plural endpoint and returns a singular session path.
_UPLOAD_TARGET = re.compile(
    rf"{re.escape(RESUMABLE_REPOSITORY_PATH)}/blobs/uploads?/"
    r"(?!\.{1,2}$)([A-Za-z0-9_.~-]{1,256})"
)
_QUERY = re.compile(r"(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9A-Fa-f]{2})+")
_REQUEST_VALUE = re.compile(r"[ -~]+")
_FIELD_NAME = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_FIELD_VALUE = re.compile(rb"[\t\x20-\x7e\x80-\xff]*")
_STATUS_LINE = re.compile(rb"HTTP/1\.[01] ([1-5][0-9]{2})(?: [\x20-\x7e]*)?")


@dataclass(frozen=True)
class TransferDiagnostics:
    """Keep bounded client observations, never a response header value or URL."""

    phase: str
    body_bytes_to_client: int
    body_bytes_sent: int | None
    headers_elapsed_ms: int | None

    def record(self) -> dict[str, Json]:
        """Serialize only allowlisted failure diagnostics."""
        return {
            "phase": self.phase,
            "body_bytes_to_client": self.body_bytes_to_client,
            "body_bytes_sent": self.body_bytes_sent,
            "headers_elapsed_ms": self.headers_elapsed_ms,
        }


class WireError(RuntimeError):
    """Report a safe error and whether the local client stopped."""

    def __init__(
        self,
        message: str,
        *,
        settled: bool = True,
        diagnostics: TransferDiagnostics | None = None,
        ack_candidate: Response | None = None,
    ) -> None:
        """Record a fixed diagnostic and the independently observed local result."""
        super().__init__(message)
        self.settled = settled
        self.diagnostics = diagnostics
        self.ack_candidate = ack_candidate


@dataclass(frozen=True)
class Response:
    """One terminal HTTP response; its repr excludes headers and body."""

    status: int
    headers: Mapping[str, str] = field(repr=False)
    body: bytes = field(default=b"", repr=False)

    def __post_init__(self) -> None:
        """Normalize header names at the protocol seam."""
        headers = {name.lower(): value for name, value in self.headers.items()}
        object.__setattr__(self, "headers", MappingProxyType(headers))


class RegistryWire(Protocol):
    """Execute one registry request without retries or redirects."""

    def request(
        self,
        method: str,
        target: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout: float,
    ) -> Response:
        """Send a request within its timeout and return a bounded response."""
        ...


def boot_time() -> float:
    """Read Linux's elapsed boot time, including suspension."""
    try:
        current = time.clock_gettime(time.CLOCK_BOOTTIME)
    except (AttributeError, OSError):
        message = "The GHCR attempt requires a readable boot clock."
        raise WireError(message) from None
    if not math.isfinite(current) or current < 0:
        message = "The GHCR boot clock returned an invalid time."
        raise WireError(message)
    return current


def boot_id() -> str:
    """Identify the boot that owns an absolute CLOCK_BOOTTIME checkpoint."""
    try:
        value = _BOOT_ID_PATH.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        message = "The GHCR attempt requires a readable boot ID."
        raise WireError(message) from None
    if not _BOOT_ID.fullmatch(value):
        message = "The GHCR boot ID is invalid."
        raise WireError(message)
    return value


class RunClock:
    """Keep fixed work windows on the original attempt's absolute clock."""

    def __init__(
        self,
        started: float,
        *,
        now: Callable[[], float],
        sleep: Callable[[float], None],
    ) -> None:
        """Bind this clock to the recorded attempt start and time source."""
        finish = started + RESUMABLE_ATTEMPT_SECONDS
        if not math.isfinite(finish) or not 0 <= started < finish:
            message = "The GHCR attempt start time is invalid."
            raise WireError(message)
        self.started = started
        self.finish = finish
        self._last = started
        self._now = now
        self._sleep = sleep

    def now(self) -> float:
        """Read the attempt clock, refusing backwards or nonfinite samples."""
        current = self._now()
        if not math.isfinite(current) or current < self._last:
            message = "The GHCR attempt clock is unverifiable."
            raise WireError(message)
        self._last = current
        return current

    def _window_end(self, current: float) -> float:
        for window in range(1, _WINDOWS + 1):
            end = self.started + window * _WINDOW
            if current < end:
                return end
        message = "The GHCR attempt deadline expired."
        raise WireError(message)

    def request_timeout(self, *, settle: bool = False) -> float:
        """Wait for a full work slot, or take only the current settlement time."""
        if settle:
            current = self.now()
            return min(REQUEST_SECONDS, self._window_end(current) - current)
        self._work_end(REQUEST_SECONDS)
        return REQUEST_SECONDS

    def write_work_end(self, timeout: float) -> float:
        """Reserve space for a pending checkpoint and a full write request."""
        return self._work_end(timeout + _PENDING_WRITE_RESERVE)

    def write_fits(
        self, work_end: float, *, timeout: float, checkpoint_pending: bool
    ) -> bool:
        """Check that a full write still fits in the already selected window."""
        required = timeout + (_PENDING_WRITE_RESERVE if checkpoint_pending else 0.0)
        return work_end - self.now() >= required

    def _work_end(self, required: float) -> float:
        current = self.now()
        while True:
            end = self._window_end(current)
            remaining = end - current
            if remaining >= required + _CHECKPOINT_RESERVE:
                return end - _CHECKPOINT_RESERVE
            if end >= self.finish:
                message = "No full GHCR work request fits before the attempt deadline."
                raise WireError(message)
            self._sleep(remaining)
            observed = self.now()
            if observed <= current:
                message = "The GHCR attempt clock did not advance while waiting."
                raise WireError(message)
            current = observed

    def check_work(self) -> None:
        """Refuse ordinary work inside the current window's settlement reserve."""
        current = self.now()
        if self._window_end(current) - current <= _CHECKPOINT_RESERVE:
            message = "The current GHCR work window expired."
            raise WireError(message)

    def check_settled(self) -> None:
        """Refuse settlement recorded after the absolute attempt deadline."""
        self._window_end(self.now())


def upload_session_id(path: str) -> str | None:
    """Accept only the upload-session paths in the selected registry repository."""
    match = _UPLOAD_TARGET.fullmatch(path)
    return match[1] if match is not None else None


def _url(method: str, target: str) -> str:
    message = "Invalid GHCR request target."
    if len(target) > _TARGET_LIMIT:
        raise WireError(message)
    local = target.removeprefix(_ORIGIN)
    path, separator, query = local.partition("?")
    session = upload_session_id(path) is not None
    query_allowed = path == "/token" or session
    if (
        not (
            session
            or path in {"/token", "/v2/", _UPLOADS}
            or _CONTENT_TARGET.fullmatch(path)
        )
        or (method == "DELETE" and not session)
        or (separator and not (query_allowed and _QUERY.fullmatch(query)))
    ):
        raise WireError(message)
    return _ORIGIN + local


def _empty_digest_commit(
    method: str, path: str, query: str, headers: Mapping[str, str]
) -> bool:
    if method != "PUT" or upload_session_id(path) is None:
        return False
    digests = [
        value
        for key, value in parse_qsl(query, keep_blank_values=True)
        if key == "digest"
    ]
    return (
        len(digests) == 1
        and re.fullmatch(_DIGEST, digests[0]) is not None
        and not any(name.lower() == "content-range" for name in headers)
    )


def _request_fields(
    method: str, headers: Mapping[str, str], body_size: int
) -> list[str]:
    fields: dict[str, str] = {}
    size = 0
    for name, value in headers.items():
        key = name.lower()
        size += len(name) + len(value) + 2
        if (
            key not in _REQUEST_FIELDS
            or key in fields
            or size > _CONFIG_LIMIT
            or not _REQUEST_VALUE.fullmatch(value)
        ):
            message = "Invalid GHCR request headers."
            raise WireError(message)
        fields[key] = value
    length = str(body_size)
    if fields.get("content-length", length) != length:
        message = "GHCR request content length does not match its body."
        raise WireError(message)
    if method in _UPLOAD_METHODS:
        fields["content-length"] = length
    result = [f"{key}: {value}" for key, value in fields.items()]
    if body_size:
        # The body pipe has no file size. Do not let curl add chunking or Expect.
        result.extend(("Transfer-Encoding:", "Expect:"))
    return result


def _config(url: str, fields: list[str]) -> bytes:
    def quote(value: str) -> str:
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = [f"url = {quote(url)}", *(f"header = {quote(line)}" for line in fields)]
    encoded = ("\n".join(lines) + "\n").encode("ascii")
    if len(encoded) > _CONFIG_LIMIT:
        message = "GHCR request configuration exceeds its finite limit."
        raise WireError(message)
    return encoded


def _parse_response(raw: bytearray, body: bytes) -> Response:
    blocks = raw.split(b"\r\n\r\n")
    message = "Malformed GHCR response headers."
    if not blocks[0] or blocks[-1]:
        raise WireError(message)
    for index, block in enumerate(blocks[:-1]):
        first, *fields = block.split(b"\r\n")
        matched = _STATUS_LINE.fullmatch(first)
        if matched is None:
            raise WireError(message)
        status = int(matched[1])
        if status >= HTTPStatus.OK:
            if index != len(blocks) - 2:
                raise WireError(message)
            break
    else:
        raise WireError(message)
    headers: dict[str, str] = {}
    for field_line in fields:
        name, separator, value = field_line.partition(b":")
        if (
            not separator
            or not _FIELD_NAME.fullmatch(name)
            or not _FIELD_VALUE.fullmatch(value)
        ):
            raise WireError(message)
        key = name.decode("ascii").lower()
        text = value.decode("latin-1").strip(" \t")
        if key in headers:
            if key in _SINGLE_RESPONSE_FIELDS:
                message = "Ambiguous GHCR response headers."
                raise WireError(message)
            text = f"{headers[key]}, {text}"
        headers[key] = text
    return Response(status, headers, body)


def _remaining(deadline: float) -> float:
    remaining = deadline - boot_time()
    if remaining <= 0:
        message = "The GHCR request deadline expired."
        raise WireError(message)
    return remaining


def _stop(process: subprocess.Popen[bytes], deadline: float) -> bool:
    if process.poll() is not None:
        return True
    try:
        process.kill()
    except OSError:
        return process.poll() is not None
    remaining = min(_CLIENT_STOP_RESERVE, max(0, deadline - boot_time()))
    try:
        process.wait(timeout=remaining)
    except subprocess.TimeoutExpired:
        return False
    return True


def _write_body(
    pipe: IO[bytes],
    chunk: Buffer,
    offset: int,
    total: int,
    ready: selectors.BaseSelector,
) -> int:
    try:
        offset += os.write(pipe.fileno(), chunk)
    except BrokenPipeError:
        # A server can send a final refusal without reading the request body.
        ready.unregister(pipe)
        pipe.close()
        return offset
    if offset == total:
        ready.unregister(pipe)
        pipe.close()
    return offset


def _read_response(
    fd: int,
    buffer: bytearray,
    limit: int,
    ready: selectors.BaseSelector,
) -> bool:
    chunk = os.read(fd, min(_PIPE_CHUNK, limit - len(buffer) + 1))
    if len(chunk) + len(buffer) > limit:
        message = "GHCR response exceeds its finite byte limit."
        raise WireError(message)
    if chunk:
        buffer.extend(chunk)
        return True
    ready.unregister(fd)
    return False


@dataclass(frozen=True)
class _CurlReport:
    size: int
    connected: float
    tls: float
    ready: float
    sent: float
    first_response: float

    @classmethod
    def parse(cls, raw: bytearray) -> _CurlReport | None:
        fields = raw.split()
        if (
            len(fields) != _CURL_REPORT_FIELDS
            or not _CURL_COUNT.fullmatch(fields[0])
            or not all(_CURL_TIME.fullmatch(value) for value in fields[1:])
        ):
            return None
        size, connected, tls, ready, sent, first_response = fields
        return cls(
            int(size),
            float(connected),
            float(tls),
            float(ready),
            float(sent),
            float(first_response),
        )

    def phase(self, size: int) -> str:
        if self.connected == 0:
            return "connect"
        if self.tls == 0:
            return "tls"
        if self.ready == 0:
            return "request-headers"
        return "upload" if self.size < size else "response-headers"

    def complete_send(self, size: int) -> bool:
        return self.size == size and 0 < self.sent <= self.first_response


def _exchange_result(  # noqa: PLR0913 - each observation comes from one fixed exchange.
    *,
    code: int | None,
    headers: bytearray,
    body: bytearray,
    report: bytearray,
    body_size: int,
    pipe_count: int,
    headers_elapsed_ms: int | None,
    allow_ack_candidate: bool,
) -> Response:
    curl = _CurlReport.parse(report)
    response = None
    header_error = "Malformed GHCR response headers."
    try:
        if headers_elapsed_ms is not None:
            response = _parse_response(headers, bytes(body) if code == 0 else b"")
    except WireError as error:
        header_error = str(error)
    diagnostics = TransferDiagnostics(
        phase=(
            "response-body"
            if response is not None
            else curl.phase(body_size)
            if curl is not None
            else "unknown"
        ),
        body_bytes_to_client=pipe_count,
        body_bytes_sent=curl.size if curl is not None else None,
        headers_elapsed_ms=headers_elapsed_ms if response is not None else None,
    )
    if code == 0:
        if response is None:
            raise WireError(header_error, diagnostics=diagnostics)
        if (
            allow_ack_candidate
            and response.status == HTTPStatus.ACCEPTED
            and (
                pipe_count != body_size or (curl is not None and curl.size != body_size)
            )
        ):
            message = "GHCR acknowledged before the client finished sending the range."
            raise WireError(message, diagnostics=diagnostics)
        return response
    candidate = (
        response
        if (
            allow_ack_candidate
            and code in _CURL_DRAIN_FAILURES
            and response is not None
            and response.status == HTTPStatus.ACCEPTED
            and pipe_count == body_size > 0
            and curl is not None
            and curl.complete_send(body_size)
        )
        else None
    )
    message = (
        "The GHCR request deadline expired."
        if code in {None, _CURL_TIMEOUT}
        else "The GHCR transport failed."
    )
    raise WireError(message, diagnostics=diagnostics, ack_candidate=candidate)


def _exchange(  # noqa: C901 - interleave the sole transport reader/writer FDs.
    process: subprocess.Popen[bytes],
    header_pipe: BinaryIO,
    body: bytes,
    deadline: float,
    *,
    allow_ack_candidate: bool,
) -> Response:
    if process.stdout is None or process.stderr is None:
        message = "The GHCR response or diagnostic pipe was not created."
        raise WireError(message)
    header_fd = header_pipe.fileno()
    body_fd = process.stdout.fileno()
    raw = bytearray()
    result = bytearray()
    report = bytearray()
    read_pipes = {
        header_fd: (raw, _HEADER_LIMIT),
        body_fd: (result, _BODY_LIMIT),
        process.stderr.fileno(): (report, _CURL_REPORT_LIMIT),
    }
    started = boot_time()
    headers_elapsed_ms: int | None = None
    offset = 0
    sending = process.stdin
    with memoryview(body) as view, selectors.DefaultSelector() as ready:
        for fd in read_pipes:
            os.set_blocking(fd, False)
            ready.register(fd, selectors.EVENT_READ)
        if sending is not None:
            os.set_blocking(sending.fileno(), False)
            ready.register(sending, selectors.EVENT_WRITE)
        while (code := process.poll()) is None or ready.get_map():
            remaining = deadline - boot_time()
            if remaining <= 0:
                break
            for key, _ in ready.select(min(remaining, _POLL_INTERVAL)):
                if boot_time() >= deadline:
                    break
                try:
                    if key.fd in read_pipes:
                        buffer, limit = read_pipes[key.fd]
                        read = _read_response(key.fd, buffer, limit, ready)
                        if read and key.fd == header_fd and raw.endswith(b"\r\n\r\n"):
                            observed = boot_time()
                            if observed < deadline:
                                headers_elapsed_ms = int(
                                    (observed - started) * _MILLIS_PER_SECOND
                                )
                    elif sending is not None:
                        offset = _write_body(
                            sending,
                            view[offset : offset + _PIPE_CHUNK],
                            offset,
                            len(view),
                            ready,
                        )
                except BlockingIOError:
                    continue
    return _exchange_result(
        code=code if boot_time() < deadline else None,
        headers=raw,
        body=result,
        report=report,
        body_size=len(body),
        pipe_count=offset,
        headers_elapsed_ms=headers_elapsed_ms,
        allow_ack_candidate=allow_ack_candidate,
    )


def _launch(  # noqa: C901, PLR0912, PLR0913 - one scope owns launch and reap.
    method: str,
    config: bytes,
    body: bytes,
    deadline: float,
    lock_fd: int | None,
    *,
    allow_ack_candidate: bool,
) -> Response:
    # Keep a short interval inside the absolute deadline to kill and reap curl.
    effect_deadline = deadline - min(_remaining(deadline) / 10, _CLIENT_STOP_RESERVE)
    executable = shutil.which("curl", path=_SYSTEM_PATH)
    if executable is None:
        message = "The GHCR transport requires system-installed curl."
        raise WireError(message)
    with os.fdopen(os.memfd_create("ghcr-request"), "w+b") as settings:
        settings.write(config)
        settings.seek(0)
        read_fd, write_fd = os.pipe()
        with (
            os.fdopen(read_fd, "rb") as header_pipe,
            os.fdopen(write_fd, "wb") as header_writer,
        ):
            remaining = _remaining(effect_deadline)
            # Give curl's numeric write-out and pipe EOF time to reach the parent.
            curl_time = remaining - min(remaining / 4, _CURL_REPORT_RESERVE)
            remaining_ms = int(curl_time * _MILLIS_PER_SECOND)
            if not remaining_ms:
                message = "The GHCR request deadline expired before launch."
                raise WireError(message)
            command = [
                executable,
                "--disable",
                "--config",
                f"/proc/self/fd/{settings.fileno()}",
                "--silent",
                "--globoff",
                "--path-as-is",
                "--http1.1",
                "--proto",
                "=https",
                "--cacert",
                _CA_BUNDLE,
                "--noproxy",
                "*",
                "--proxy",
                "",
                "--retry",
                "0",
                "--max-redirs",
                "0",
                "--max-time",
                f"{remaining_ms / _MILLIS_PER_SECOND:.3f}",
                "--dump-header",
                f"/proc/self/fd/{write_fd}",
                "--write-out",
                _CURL_WRITE_OUT,
                "--request",
                method,
            ]
            if method == "HEAD":
                command.extend(("--head", "--output", os.devnull))
            if body:
                command.extend(("--upload-file", "-"))
            inherited: tuple[int, ...] = (settings.fileno(), write_fd)
            if lock_fd is not None:
                inherited = (*inherited, lock_fd)
            process = subprocess.Popen(  # noqa: S603 - System binary and fixed arguments; request data is on private FDs.
                command,
                stdin=subprocess.PIPE if body else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env={},
                pass_fds=inherited,
                bufsize=0,
            )
            try:
                header_writer.close()
                return _exchange(
                    process,
                    header_pipe,
                    body,
                    effect_deadline,
                    allow_ack_candidate=allow_ack_candidate,
                )
            except BaseException as error:
                settled = _stop(process, deadline)
                if isinstance(error, KeyboardInterrupt):
                    message = "The GHCR request was interrupted."
                    raise WireError(message, settled=settled) from None
                if isinstance(error, OSError):
                    message = "The GHCR transport failed."
                    raise WireError(message, settled=settled) from None
                if isinstance(error, WireError) and not settled:
                    raise WireError(
                        str(error), settled=False, diagnostics=error.diagnostics
                    ) from None
                raise
            finally:
                if process.stdin is not None:
                    process.stdin.close()
                if process.stdout is not None:
                    process.stdout.close()
                if process.stderr is not None:
                    process.stderr.close()


class CurlWire:
    """Use a fresh verified HTTPS connection and retain no authorization."""

    def __init__(self, *, lock_fd: int | None = None) -> None:
        """Borrow the attempt's flock so curl retains it if the parent dies."""
        if lock_fd is not None and (lock_fd < 0 or lock_fd in {0, 1, 2}):
            message = "The GHCR attempt lock must not use a standard stream FD."
            raise WireError(message)
        self._lock_fd = lock_fd

    def request(
        self,
        method: str,
        target: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout: float,
    ) -> Response:
        """Send a direct GHCR request; keep credentials and Location off argv."""
        now = boot_time()
        if not math.isfinite(timeout) or not 0 < timeout <= EMPTY_COMMIT_SECONDS:
            message = "Invalid GHCR request timeout."
            raise WireError(message)
        if method not in _METHODS or (body and method not in _UPLOAD_METHODS):
            message = "Invalid GHCR request method or body."
            raise WireError(message)
        if len(body) > _BODY_LIMIT:
            message = "GHCR request exceeds its finite body limit."
            raise WireError(message)
        deadline = now + timeout
        url = _url(method, target)
        path, _, query = url.removeprefix(_ORIGIN).partition("?")
        if timeout > REQUEST_SECONDS and (
            body or not _empty_digest_commit(method, path, query, headers)
        ):
            message = "Invalid GHCR request timeout."
            raise WireError(message)
        config = _config(url, _request_fields(method, headers, len(body)))
        allow_ack_candidate = method == "PATCH" and upload_session_id(path) is not None
        try:
            return _launch(
                method,
                config,
                body,
                deadline,
                self._lock_fd,
                allow_ack_candidate=allow_ack_candidate,
            )
        except OSError:
            message = "The GHCR transport could not start."
            raise WireError(message) from None
