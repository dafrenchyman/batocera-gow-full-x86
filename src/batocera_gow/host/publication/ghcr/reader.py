"""One bounded HTTP response reader and independent curl send observations."""

from __future__ import annotations

import re
from dataclasses import dataclass
from http import HTTPStatus

from batocera_gow.host.publication.ghcr.responses import (
    Response,
    TransferDiagnostics,
    WireError,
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

_CURL_TIMEOUT = 28
_CURL_DRAIN_FAILURES = frozenset({18, _CURL_TIMEOUT, 56})

_CURL_REPORT_FIELDS = 6
_CURL_REPORT_LIMIT = 512
_CURL_COUNT = re.compile(rb"[0-9]{1,9}")
_CURL_TIME = re.compile(rb"[0-9]{1,5}\.[0-9]{6}")

_MILLIS_PER_SECOND = 1000
_FIELD_NAME = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_FIELD_VALUE = re.compile(rb"[\t\x20-\x7e\x80-\xff]*")
_STATUS_LINE = re.compile(rb"HTTP/1\.[01] ([1-5][0-9]{2})(?: [\x20-\x7e]*)?")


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


def exchange_result(  # noqa: PLR0913 - each observation comes from one fixed exchange.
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
    """Classify one completed exchange without leaking headers or session URLs."""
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
