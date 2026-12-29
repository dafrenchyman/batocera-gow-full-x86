"""Preserved exact GHCR transport contracts."""

import json
import ssl
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.publication.ghcr import transport as ghcr_wire
from batocera_gow.host.publication.ghcr.responses import Response, WireError
from batocera_gow.host.publication.ghcr.transport import CurlWire
from batocera_gow.host.remote_payload.json_data import record

from .fixtures import Case, fresh
from .tls_fixture import loopback_exchange, patch_reply
from .values import BEARER, LOCATION, REPOSITORY


def test_curl_allows_long_budget_for_empty_digest_commit(
    case: Case,
    loopback_tls: tuple[Path, ssl.SSLContext],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reach the real HTTPS peer with the one allowed long request form."""
    certificate, tls = loopback_tls
    target = LOCATION.removeprefix("https://ghcr.io")
    reply = b"HTTP/1.1 201 Created\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    with loopback_exchange(tls, reply=reply, hold_open=False, method="PUT") as (
        port,
        observed,
    ):
        monkeypatch.setattr(ghcr_wire, "_ORIGIN", f"https://localhost:{port}")
        monkeypatch.setattr(ghcr_wire, "_CA_BUNDLE", str(certificate))
        response = CurlWire().request(
            method="PUT",
            target=f"{target}&digest={case.prepared.config_blob.digest}",
            headers={"Content-Length": "0"},
            body=b"",
            timeout=240,
        )
    assert response.status == 201
    assert observed == [b""]


@pytest.mark.parametrize(
    "exchange",
    [
        ("PATCH", "digest", b"range", 30.001),
        ("PUT", "digest", b"final range", 30.001),
        ("PUT", "session", b"", 30.001),
        ("PUT", "manifest", b"", 30.001),
        ("GET", "digest", b"", 30.001),
        ("PUT", "digest", b"", 240.001),
    ],
)
def test_curl_refuses_a_long_budget_outside_empty_digest_commit(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
    exchange: tuple[str, str, bytes, float],
) -> None:
    """Wrong methods, targets, bodies or lengths fail before a connection."""
    method, route, body, timeout = exchange
    monkeypatch.setattr(ghcr_wire, "_ORIGIN", "https://localhost:1")
    session = LOCATION.removeprefix("https://ghcr.io")
    targets = {
        "digest": f"{session}&digest={case.prepared.config_blob.digest}",
        "session": session,
        "manifest": f"{REPOSITORY}/manifests/exact-fixture",
    }
    with pytest.raises(WireError, match="Invalid GHCR request timeout"):
        CurlWire().request(
            method=method, target=targets[route], headers={}, body=body, timeout=timeout
        )


@pytest.mark.parametrize(
    ("fault", "hold_open"),
    [
        ("valid", True),
        ("valid", False),
        ("missing", True),
        ("truncated", False),
        ("foreign", False),
        ("wrong-session", False),
        ("wrong-range", False),
        ("duplicate", False),
    ],
)
def test_real_patch_body_drain_failure_retains_only_exact_ack(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
    loopback_tls: tuple[Path, ssl.SSLContext],
    fault: str,
    *,
    hold_open: bool,
) -> None:
    """HTTP headers can prove an acknowledgment even if the body never completes."""
    certificate, tls = loopback_tls
    reply = patch_reply()
    if fault == "missing":
        reply = b""
    if fault == "truncated":
        reply = reply.split(b"\r\n\r\n")[0]
    if fault == "foreign":
        reply = patch_reply(location="https://other.invalid/private-session")
    if fault == "wrong-session":
        reply = patch_reply(location=LOCATION.replace("session-7", "session-8"))
    if fault == "wrong-range":
        reply = patch_reply(range_value="0-9")
    if fault == "duplicate":
        reply = reply.replace(b"Range: 0-10\r\n", b"Range: 0-10\r\nRange: 0-10\r\n")
    with loopback_exchange(tls, reply=reply, hold_open=hold_open) as (port, observed):
        monkeypatch.setattr(ghcr_wire, "_ORIGIN", f"https://localhost:{port}")
        monkeypatch.setattr(ghcr_wire, "_CA_BUNDLE", str(certificate))

        def patch(headers: Mapping[str, str], body: bytes) -> Response:
            return CurlWire().request(
                "PATCH",
                LOCATION.removeprefix("https://ghcr.io"),
                headers=headers,
                body=body,
                timeout=0.8,
            )

        case.registry.first_patch_wire = patch
        if fault == "valid":
            binding = case.start(status_read=False).publish(fresh=fresh)
            assert binding.digest == case.prepared.digest
            evidence = record(case.registry.checkpoint()["recovered_range"])
            assert evidence["next_offset"] == 11
            assert evidence["phase"] == "response-body"
            assert evidence["body_bytes_sent"] == 11
            assert evidence["headers_elapsed_ms"] is not None
        else:
            with pytest.raises(WireError) as stopped:
                case.start(status_read=False).publish(fresh=fresh)
            assert stopped.value.settled
            state = case.registry.checkpoint()
            assert record(state["active"])["offset"] == 0
            assert state["spent"] == 11
            failure = record(state["failure"])
            evidence = record(failure["transfer"])
            assert evidence["body_bytes_sent"] == 11
            assert evidence["phase"] == (
                "response-headers"
                if fault in {"missing", "truncated", "duplicate"}
                else "response-body"
            )
            assert LOCATION not in repr(stopped.value)
            assert "private-session" not in json.dumps(failure)
    assert observed == [case.prepared.config[:11]]
    assert sum(item.method == "POST" for item in case.registry.calls) == 1


def test_real_early_202_without_full_body_send_is_not_ack(
    monkeypatch: pytest.MonkeyPatch,
    loopback_tls: tuple[Path, ssl.SSLContext],
) -> None:
    """A syntactically exact response cannot substitute for finishing the upload."""
    certificate, tls = loopback_tls
    body = b"x" * (4 * 1024 * 1024)
    reply = patch_reply(range_value="0-4194303")
    with loopback_exchange(tls, reply=reply, hold_open=True, read_body=False) as (
        port,
        observed,
    ):
        monkeypatch.setattr(ghcr_wire, "_ORIGIN", f"https://localhost:{port}")
        monkeypatch.setattr(ghcr_wire, "_CA_BUNDLE", str(certificate))
        with pytest.raises(WireError) as stopped:
            CurlWire().request(
                "PATCH",
                LOCATION.removeprefix("https://ghcr.io"),
                headers={
                    "Authorization": f"Bearer {BEARER}",
                    "Content-Range": "0-4194303",
                },
                body=body,
                timeout=0.8,
            )
        assert stopped.value.ack_candidate is None
        assert stopped.value.diagnostics is not None
        sent = stopped.value.diagnostics.body_bytes_sent
        assert sent is not None
        assert sent < len(body)
        assert stopped.value.diagnostics.headers_elapsed_ms is not None
    assert observed == []


@pytest.mark.parametrize(
    "target",
    [
        f"https://other.invalid{REPOSITORY}/blobs/upload/session-7",
        "https://ghcr.io/v2/dafrenchyman/other-repo/blobs/upload/session-7",
        f"https://ghcr.io{REPOSITORY}/blobs/upload/../session-7",
    ],
)
def test_wire_refuses_unsafe_session_target_before_opening_a_client(
    target: str,
) -> None:
    """The concrete transport fails locally on an unsafe request target."""
    with pytest.raises(WireError, match="Invalid GHCR request target"):
        CurlWire().request(
            method="GET",
            target=target,
            headers={"Authorization": "Bearer refused"},
            body=b"",
            timeout=0.1,
        )
