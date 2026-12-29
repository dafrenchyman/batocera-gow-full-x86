"""Direct credential-private curl requests with one child cleanup owner."""

# Keep buffer and mapping annotations available without runtime typing imports.
from __future__ import annotations

import math
import os
import re
import selectors
import shutil
import subprocess
from typing import IO, TYPE_CHECKING, BinaryIO
from urllib.parse import parse_qsl

from batocera_gow.host.publication.ghcr.clock import (
    EMPTY_COMMIT_SECONDS,
    REQUEST_SECONDS,
    boot_time,
)
from batocera_gow.host.publication.ghcr.reader import exchange_result
from batocera_gow.host.publication.ghcr.responses import Response, WireError
from batocera_gow.host.publication.ghcr.targets import (
    APPLICATION_REPOSITORY_PATH,
    RESUMABLE_REPOSITORY_PATH,
    upload_session_id,
)

if TYPE_CHECKING:
    from collections.abc import Buffer, Mapping

_ORIGIN = "https://ghcr.io"
_SYSTEM_PATH = f"{os.defpath}:/run/current-system/sw/bin"
_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"
_METHODS = frozenset({"GET", "HEAD", "POST", "PATCH", "PUT", "DELETE"})
_UPLOAD_METHODS = frozenset({"POST", "PATCH", "PUT"})
_REQUEST_FIELDS = frozenset(
    {"accept", "authorization", "content-length", "content-range", "content-type"}
)

_CLIENT_STOP_RESERVE = 0.05
_CURL_REPORT_RESERVE = 0.15

_POLL_INTERVAL = 0.05

_CURL_WRITE_OUT = (
    "%{stderr}%{size_upload} %{time_connect} %{time_appconnect} "
    "%{time_pretransfer} %{time_posttransfer} %{time_starttransfer}\n"
)

_CURL_REPORT_LIMIT = 512

_CONFIG_LIMIT = 64 * 1024
_TARGET_LIMIT = 16 * 1024
_HEADER_LIMIT = 64 * 1024
_BODY_LIMIT = 16 * 1024 * 1024
_PIPE_CHUNK = 64 * 1024
_MILLIS_PER_SECOND = 1000

_DIGEST = r"sha256:[0-9a-f]{64}"
_CONTENT_SUFFIX = re.compile(
    rf"/(?:blobs/{_DIGEST}|manifests/(?:{_DIGEST}|[A-Za-z0-9_][A-Za-z0-9_.-]{{0,127}}))"
)
_QUERY = re.compile(r"(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9A-Fa-f]{2})+")
_REQUEST_VALUE = re.compile(r"[ -~]+")


def _url(*, method: str, target: str, repository_path: str) -> str:
    message = "Invalid GHCR request target."
    if len(target) > _TARGET_LIMIT:
        raise WireError(message)
    local = target.removeprefix(_ORIGIN)
    path, separator, query = local.partition("?")
    session = upload_session_id(path, repository_path) is not None
    query_allowed = path == "/token" or session
    if (
        not (
            session
            or path in {"/token", "/v2/", repository_path + "/blobs/uploads/"}
            or (
                path.startswith(repository_path)
                and _CONTENT_SUFFIX.fullmatch(path[len(repository_path) :])
            )
        )
        or (method == "DELETE" and not session)
        or (separator and not (query_allowed and _QUERY.fullmatch(query)))
    ):
        raise WireError(message)
    return _ORIGIN + local


def _empty_digest_commit(
    *,
    method: str,
    path: str,
    query: str,
    headers: Mapping[str, str],
    repository_path: str,
) -> bool:
    if method != "PUT" or upload_session_id(path, repository_path) is None:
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
    return exchange_result(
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

    def __init__(
        self,
        *,
        lock_fd: int | None = None,
        repository_path: str = RESUMABLE_REPOSITORY_PATH,
    ) -> None:
        """Borrow the attempt's flock so curl retains it if the parent dies."""
        if lock_fd is not None and (lock_fd < 0 or lock_fd in {0, 1, 2}):
            message = "The GHCR attempt lock must not use a standard stream FD."
            raise WireError(message)
        self._lock_fd = lock_fd
        if repository_path not in {
            RESUMABLE_REPOSITORY_PATH,
            APPLICATION_REPOSITORY_PATH,
        }:
            message = "The GHCR transport requires a dedicated project repository."
            raise WireError(message)
        self._repository_path = repository_path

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
        url = _url(method=method, target=target, repository_path=self._repository_path)
        path, _, query = url.removeprefix(_ORIGIN).partition("?")
        if timeout > REQUEST_SECONDS and (
            body
            or not _empty_digest_commit(
                method=method,
                path=path,
                query=query,
                headers=headers,
                repository_path=self._repository_path,
            )
        ):
            message = "Invalid GHCR request timeout."
            raise WireError(message)
        config = _config(url, _request_fields(method, headers, len(body)))
        allow_ack_candidate = (
            method == "PATCH"
            and upload_session_id(path, self._repository_path) is not None
        )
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
