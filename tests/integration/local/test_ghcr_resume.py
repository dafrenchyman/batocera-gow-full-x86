"""Deterministic exact-byte/offset proof through the resumable registry seam."""

import gzip
import hashlib
import json
import socket
import ssl
import stat
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import pytest

from batocera_gow.host import ghcr_inputs, ghcr_wire, stock_resume
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.ghcr_inputs import (
    LAYER_MEDIA_TYPE,
    STOCK_43,
    Blob,
    ExactBase,
    PreparedBase,
    admit_base,
    prepare_layer,
)
from batocera_gow.host.ghcr_resume import (
    ResumeAttempt,
    ResumeError,
    TerminalSpool,
    UploadPolicy,
    checkpoint_start,
)
from batocera_gow.host.ghcr_wire import CurlWire, Response, RunClock, WireError
from batocera_gow.host.native_remote import storage_observation
from batocera_gow.host.registry_auth import GitHubLogin
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence
from batocera_gow.host.stock_resume import resumable_attempt

_REPOSITORY = "/v2/dafrenchyman/batocera-gow-stock-base"
_REFERENCE = "ghcr.io/dafrenchyman/batocera-gow-stock-base:exact-fixture"
_LOCATION = (
    f"https://ghcr.io{_REPOSITORY}/blobs/uploads/session-7?opaque=a%2Bb&keep=%2F"
)
_BEARER = "private-test-bearer"


def digest(body: bytes) -> str:
    """Identify fixture content by its registry digest."""
    return "sha256:" + hashlib.sha256(body).hexdigest()


@dataclass
class SimClock:
    """Advance only on an explicit simulated network or scheduling action."""

    current: float = 100
    waits: list[float] = field(default_factory=list)

    def read(self) -> float:
        """Read the deterministic current time."""
        return self.current

    def wait(self, delay: float) -> None:
        """Advance to the next work window without waiting in real time."""
        self.waits.append(delay)
        self.current += delay


class Interrupted(BaseException):
    """Stop the test driver immediately, leaving the pre-send disk record."""


@dataclass(frozen=True)
class Request:
    """A single independently observed registry request."""

    method: str
    target: str
    body: bytes
    at: float
    timeout: float


class Registry:
    """Model private partial bytes, committed descriptors and manifest separately."""

    def __init__(
        self, directory: Path, prepared: PreparedBase, clock: SimClock
    ) -> None:
        """Start with only the layer reusable by exact target HEAD."""
        self.directory = directory
        self.prepared = prepared
        self.clock = clock
        self.calls: list[Request] = []
        self.committed = {
            layer.blob.digest: layer.blob.size for layer in prepared.layers
        }
        self.upload = prepared.config
        self.next_uploads: list[bytes] = []
        self.partial = bytearray()
        self.manifest: bytes | None = None
        self.location = _LOCATION
        self.first_patch = "ok"
        self.status = "exact"
        self.head_mismatch = False
        self.lose_commits = False
        self.last_patch_time: float | None = None
        self.commit_wait = 0.0
        self.commit_missing = False
        self.cross_window = False
        self.manifest_readback = True
        self.first_patch_wire: Callable[[Mapping[str, str], bytes], Response] | None = (
            None
        )

    def checkpoint(self) -> dict[str, Json]:
        """Read independently durable progress, as a later client would."""
        path = self.directory / "checkpoint.json"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        content = path.read_text(encoding="utf-8")
        assert _BEARER not in content
        return record(decode(content))

    def request(
        self,
        method: str,
        target: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout: float,
    ) -> Response:
        """Enforce the fixture protocol and return only its reached reply."""
        empty_commit = method == "PUT" and not body and "digest=" in target
        assert 0 < timeout <= (240 if empty_commit else 30)
        assert headers["Authorization"] == f"Bearer {_BEARER}"
        if method != "DELETE":
            window_end = 100 + 300 * (1 + (self.clock.current - 100) // 300)
            assert self.clock.current + timeout <= window_end - 5
        self.calls.append(
            Request(
                method=method,
                target=target,
                body=body,
                at=self.clock.current,
                timeout=timeout,
            )
        )
        path = urlsplit(target).path
        if method == "HEAD":
            return self._head(path)
        if "/manifests/" in path:
            return self._manifest(method, path, body)
        if method == "POST":
            assert target == f"{_REPOSITORY}/blobs/uploads/"
            assert body == b""
            assert headers["Content-Length"] == "0"
            assert record(self.checkpoint()["active"])["phase"] == "opening"
            if self.next_uploads:
                self.upload = self.next_uploads.pop(0)
                self.partial.clear()
                self.location = _LOCATION.replace(
                    "session-7", f"session-{len(self.calls)}"
                )
            return Response(
                status=202, headers={"Range": "0-0", "Location": self.location}
            )
        assert target.startswith(self.location)
        return self._session_request(
            method=method, target=target, headers=headers, body=body
        )

    def _session_request(
        self, *, method: str, target: str, headers: Mapping[str, str], body: bytes
    ) -> Response:
        if method == "PATCH":
            response = self._patch(headers, body)
            ack_time = self.last_patch_time
            if ack_time is not None and len(self.partial) == len(self.upload):
                self.clock.current = ack_time
            return response
        if method == "GET":
            if self.status == "redirect":
                return Response(
                    status=303, headers={"Location": "https://github.com/unknown"}
                )
            end = len(self.partial) - (2 if self.status == "partial" else 1)
            return Response(
                status=204, headers={"Range": f"0-{end}", "Location": self.location}
            )
        if method == "DELETE":
            assert target == self.location
            return Response(405, {})
        assert method == "PUT"
        separator = "&" if "?" in self.location else "?"
        target_digest = digest(self.upload)
        assert target == f"{self.location}{separator}digest={target_digest}"
        assert record(self.checkpoint()["active"])["phase"] == "commit-pending"
        if body:
            start = len(self.partial)
            assert headers["Content-Range"] == f"{start}-{start + len(body) - 1}"
        self.partial.extend(body)
        assert self.partial == self.upload
        self.clock.current += self.commit_wait
        if self.commit_missing:
            message = "The whole-blob response was lost before verification"
            raise WireError(message)
        self.committed[target_digest] = len(self.partial)
        if self.lose_commits:
            message = "The whole-blob response was lost"
            raise WireError(message)
        return Response(201, {})

    def _head(self, path: str) -> Response:
        key = path.rsplit("/", 1)[-1]
        size = self.committed.get(key)
        if size is None:
            return Response(404, {})
        return Response(
            status=200,
            headers={
                "Docker-Content-Digest": key,
                "Content-Length": str(size + self.head_mismatch),
            },
        )

    def _manifest(self, method: str, path: str, body: bytes) -> Response:
        target = path.rsplit("/", 1)[-1]
        if method == "PUT":
            assert target == "exact-fixture"
            assert set(self.committed) == {
                item.digest for item in self.prepared.descriptors
            }
            assert self.checkpoint()["manifest_pending"] is True
            assert body == self.prepared.manifest
            self.manifest = body
            if self.lose_commits:
                message = "The manifest response was lost"
                raise WireError(message)
            return Response(201, {})
        assert method == "GET"
        if self.manifest is None or target not in {
            "exact-fixture",
            digest(self.manifest),
        }:
            return Response(404, {})
        if target != "exact-fixture" and not self.manifest_readback:
            return Response(404, {})
        return Response(
            status=200,
            headers={"Docker-Content-Digest": digest(self.manifest)},
            body=self.manifest,
        )

    def _patch(self, headers: Mapping[str, str], body: bytes) -> Response:
        start = len(self.partial)
        end = start + len(body)
        state = self.checkpoint()
        pending = record(state["active"])
        assert pending["phase"] == "patch-pending"
        assert pending["offset"] == start
        assert pending["end"] == end
        assert pending["location"] == self.location
        verified = sequence(state["verified_commits"])
        assert state["spent"] == end + sum(
            size for key, size in self.committed.items() if key in verified
        )
        assert headers["Content-Range"] == f"{start}-{end - 1}"
        assert headers["Content-Length"] == str(len(body))
        assert body == self.upload[start:end]
        self.partial.extend(body)
        if start == 0:
            if self.cross_window:
                self.clock.current += 19
            if self.first_patch_wire is not None:
                return self.first_patch_wire(headers, body)
            if self.first_patch == "crash":
                raise Interrupted
            if self.first_patch == "timeout":
                message = "The first range acknowledgment was lost"
                raise WireError(message)
            if self.first_patch == "416":
                return Response(416, {})
            if self.first_patch == "unsettled":
                message = "The client did not prove settlement"
                raise WireError(message, settled=False)
            if self.first_patch == "contradictory":
                return Response(
                    status=202, headers={"Range": f"0-{end}", "Location": self.location}
                )
            if self.first_patch == "foreign":
                return Response(
                    status=202,
                    headers={
                        "Range": f"0-{end - 1}",
                        "Location": "https://other.invalid/private-session",
                    },
                )
        return Response(
            status=202, headers={"Range": f"0-{end - 1}", "Location": self.location}
        )


@dataclass
class Case:
    """Tiny real disk inputs and an independently controlled registry."""

    registry: Registry
    clock: SimClock
    prepared: PreparedBase

    def start(
        self,
        *,
        ranged_commit: bool = False,
        status_read: bool = True,
        upload_only: str | None = None,
        expected_missing: frozenset[str] | None = None,
        authorize: Callable[[str, float], str] | None = None,
    ) -> ResumeAttempt:
        """Open a new client for the exact attempt, borrowing the original clock."""
        original = checkpoint_start(self.registry.directory, "test-boot")
        clock = RunClock(
            started=100 if original is None else original,
            now=self.clock.read,
            sleep=self.clock.wait,
        )
        return ResumeAttempt(
            directory=self.registry.directory,
            reference=_REFERENCE,
            prepared=self.prepared,
            clock=clock,
            boot="test-boot",
            policy=UploadPolicy(
                range_bytes=11,
                ranged_commit=ranged_commit,
                status_read=status_read,
                cancel=True,
                upload_only=upload_only,
                expected_missing=expected_missing,
            ),
            encoder=None,
            wire=self.registry,
            authorize=authorize or (lambda _operation, _timeout: _BEARER),
        )


@pytest.fixture
def case(tmp_path: Path) -> Case:
    """Prepare an original config and the encoded descriptor for one tiny layer."""
    (tmp_path / ".git").mkdir()
    generation = tmp_path / "output/base"
    layer = generation / "layers/stock-000.tar"
    proof = generation / "verification/proof.json"
    layer.parent.mkdir(parents=True)
    proof.parent.mkdir()
    tar = b"unchanged physical layer bytes"
    layer.write_bytes(tar)
    encoded = gzip.compress(tar, mtime=0)
    config = (
        b'{"rootfs":{"type":"layers","diff_ids":["' + digest(tar).encode() + b'"]}}\n'
    )
    proof.with_name("image-config.json").write_bytes(config)
    descriptor = Blob(
        digest=digest(encoded), size=len(encoded), media_type=LAYER_MEDIA_TYPE
    )
    prepared = admit_base(
        paths=ProjectPaths(tmp_path),
        producer={
            "image_id": digest(config),
            "verification": str(proof.relative_to(tmp_path)),
            "layers": [digest(tar)],
            "physical_layer_limit_bytes": 9_000_000_000,
            "physical_layers": [
                {"path": str(layer.relative_to(tmp_path)), "bytes": len(tar)}
            ],
        },
        exact=ExactBase(
            reference=_REFERENCE,
            image=digest(config),
            layers=(descriptor,),
            tar_names=(layer.name,),
        ),
    )
    scratch = generation / "private"
    scratch.mkdir(mode=0o700)
    clock = SimClock()
    return Case(
        registry=Registry(directory=scratch, prepared=prepared, clock=clock),
        clock=clock,
        prepared=prepared,
    )


def fresh() -> None:
    """Borrow an already admitted tiny input; the Publisher exercises real freshness."""


@pytest.mark.parametrize(
    "location",
    [
        _LOCATION,
        f"https://ghcr.io{_REPOSITORY}/blobs/upload/session-7",
        f"https://ghcr.io{_REPOSITORY}/blobs/upload/session-7?opaque=a%2Bb",
    ],
)
@pytest.mark.parametrize("ranged_commit", [False, True])
def test_cross_window_continues_exact_session_and_reads_lost_commits(
    case: Case, *, ranged_commit: bool, location: str
) -> None:
    """No body is resent when the whole-blob or manifest response disappears."""
    case.registry.cross_window = True
    case.registry.location = location
    case.clock.current = 351
    case.registry.lose_commits = True
    result = case.start(ranged_commit=ranged_commit).publish(fresh=fresh)
    calls = case.registry.calls
    patches = [item for item in calls if item.method == "PATCH"]
    assert [item.at for item in patches[:2]] == [351, 400]
    assert case.clock.waits == [30]
    assert {item.target for item in patches} == {location}
    assert sum(item.method == "POST" for item in calls) == 1
    puts = [item for item in calls if item.method == "PUT"]
    assert len(puts) == 2
    assert (len(puts[0].body) > 0) is ranged_commit
    assert (
        b"".join(item.body for item in patches) + puts[0].body == case.prepared.config
    )
    assert result.digest == digest(puts[1].body)
    assert calls[-2].target.endswith("/manifests/exact-fixture")
    assert calls[-1].target.endswith("/manifests/" + result.digest)
    state = case.registry.checkpoint()
    assert state["verified_commits"] == [case.prepared.config_blob.digest]
    assert state["spent"] == len(case.prepared.config) + len(case.prepared.manifest)
    assert state["spent"] == state["budget"]
    assert location not in json.dumps(state)


def test_exact_missing_projection_refuses_new_missing_blob_without_writing(
    case: Case,
) -> None:
    """The path used for timing must match what GHCR actually needs now."""
    case.registry.committed.clear()
    with pytest.raises(ResumeError, match="missing descriptors differ"):
        case.start(
            expected_missing=frozenset({case.prepared.config_blob.digest}),
        ).publish(fresh=fresh)
    assert all(call.method in {"GET", "HEAD"} for call in case.registry.calls)
    assert case.registry.checkpoint()["spent"] == 0
    assert case.registry.checkpoint()["spool"] is None


def test_exact_missing_projection_uploads_separate_sessions_and_binds_in_order(
    case: Case,
) -> None:
    """Two missing descriptors use distinct sessions and one exact manifest."""
    case.registry.committed.clear()
    attempt = case.start(
        expected_missing=frozenset(blob.digest for blob in case.prepared.descriptors),
    )
    layer_bytes = gzip.compress(case.prepared.layers[0].path.read_bytes(), mtime=0)
    spool = case.registry.directory / "layer.gzip"
    spool.write_bytes(layer_bytes)
    spool.chmod(0o600)
    case.registry.next_uploads = [layer_bytes, case.prepared.config]
    binding = attempt.publish(fresh=fresh)
    assert binding.digest == case.prepared.digest
    assert not binding.reused
    calls = case.registry.calls
    assert sum(call.method == "POST" for call in calls) == 2
    patch_locations = list(
        dict.fromkeys(call.target for call in calls if call.method == "PATCH")
    )
    assert len(patch_locations) == 2
    assert [
        b"".join(
            call.body
            for call in calls
            if call.method == "PATCH" and call.target == location
        )
        for location in patch_locations
    ] == [layer_bytes, case.prepared.config]
    assert [
        call.timeout
        for call in calls
        if "digest=" in call.target and call.method == "PUT"
    ] == [240, 240]
    assert case.registry.manifest == case.prepared.manifest
    assert case.registry.checkpoint()["spent"] == len(layer_bytes) + len(
        case.prepared.config
    ) + len(case.prepared.manifest)
    assert not spool.exists()


@pytest.mark.parametrize(
    ("last_ack_at", "commit_at"),
    [(154, 154), (156, 400), (7056, None)],
)
def test_empty_commit_needs_one_full_slot_on_the_original_clock(
    case: Case, last_ack_at: float, commit_at: float | None
) -> None:
    """A late empty commit waits for the next window or refuses at the hard cap."""
    case.clock.current = 7000 if commit_at is None else 100
    case.registry.last_patch_time = last_ack_at
    case.registry.commit_wait = 40
    attempt = case.start()
    if commit_at is None:
        with pytest.raises(WireError, match="No full GHCR work request"):
            attempt.publish(fresh=fresh)
        active = record(case.registry.checkpoint()["active"])
        assert active["phase"] == "open"
        assert active["offset"] == len(case.prepared.config)
        assert all(call.method != "PUT" for call in case.registry.calls)
    else:
        assert attempt.publish(fresh=fresh).digest == case.prepared.digest
        commit = next(call for call in case.registry.calls if call.method == "PUT")
        assert commit.at == commit_at
        assert commit.timeout == 240
        assert commit.body == b""
    assert all(
        call.timeout == 30 for call in case.registry.calls if call.method == "PATCH"
    )
    assert case.registry.checkpoint()["finish"] == 7300


def test_unverified_empty_commit_leaves_only_exact_digest_readback(case: Case) -> None:
    """An empty commit with no exact HEAD proof remains pending without replay."""
    case.registry.commit_missing = True
    with pytest.raises(WireError, match="lost before verification"):
        case.start().publish(fresh=fresh)
    calls = case.registry.calls
    assert calls[-2].method == "PUT"
    assert calls[-2].timeout == 240
    assert calls[-1].method == "HEAD"
    assert calls[-1].timeout == 30
    assert calls[-1].target.endswith("/blobs/" + case.prepared.config_blob.digest)
    state = case.registry.checkpoint()
    assert record(state["active"])["phase"] == "commit-pending"
    assert state["verified_commits"] == []
    assert state["manifest_pending"] is False
    count = len(calls)
    with pytest.raises(ResumeError, match="authorized attempt stopped"):
        case.start()
    assert len(calls) == count


def test_empty_commit_refuses_bearer_that_cannot_cover_next_window(case: Case) -> None:
    """A bearer valid at the last range acknowledgment can expire during the wait."""
    case.registry.last_patch_time = 156

    def authorize(_operation: str, timeout: float) -> str:
        if case.clock.current + timeout > 639:
            message = "The fixture bearer cannot cover this request"
            raise ResumeError(message)
        return _BEARER

    with pytest.raises(ResumeError, match="bearer cannot cover"):
        case.start(authorize=authorize).publish(fresh=fresh)
    assert case.clock.waits == [244]
    assert record(case.registry.checkpoint()["active"])["phase"] == "open"
    assert all(call.method != "PUT" for call in case.registry.calls)


def test_empty_commit_is_not_sent_if_pending_checkpoint_uses_slot(case: Case) -> None:
    """Stop rather than shift or shorten a commit already checkpointed in a window."""
    case.registry.last_patch_time = 154

    def authorize(operation: str, _timeout: float) -> str:
        if operation == "blob-commit":
            active = record(case.registry.checkpoint()["active"])
            if active["phase"] == "commit-pending":
                case.clock.current += 2
        return _BEARER

    with pytest.raises(ResumeError, match="No full GHCR commit request fits"):
        case.start(authorize=authorize).publish(fresh=fresh)
    assert case.registry.checkpoint()["spent"] == len(case.prepared.config)
    assert record(case.registry.checkpoint()["active"])["phase"] == "commit-pending"
    assert all(call.method not in {"PUT", "DELETE"} for call in case.registry.calls)


@pytest.mark.parametrize("failure", ["timeout", "416", "contradictory"])
@pytest.mark.parametrize("status", ["partial", "redirect"])
def test_unknown_range_stops_without_replay(
    case: Case, failure: str, status: str
) -> None:
    """Neither contradictory status nor a redirect authorizes another write."""
    case.registry.first_patch = failure
    case.registry.status = status
    with pytest.raises(
        (ResumeError, WireError), match=r"first range|HTTP 416|cumulative acknowledged"
    ):
        case.start().publish(fresh=fresh)
    assert [
        item.method
        for item in case.registry.calls
        if item.method in {"POST", "PATCH", "PUT", "DELETE"}
    ] == ["POST", "PATCH", "DELETE"]
    state = case.registry.checkpoint()
    assert state["remote_cleanup"] == "unknown"
    assert state["spent"] == 11
    assert record(state["active"])["offset"] == 0
    assert record(state["failure"])["client_cleanup_complete"] is True
    with pytest.raises(ResumeError, match="one authorized attempt stopped"):
        case.start()


@pytest.mark.parametrize("fault", ["unsettled", "foreign"])
def test_unproved_local_settlement_or_other_session_refuses(
    case: Case, fault: str
) -> None:
    """No request transfers credentials to a returned other origin."""
    case.registry.first_patch = fault
    case.registry.status = "redirect"
    with pytest.raises((ResumeError, WireError), match=r"settlement|different origin"):
        case.start().publish(fresh=fresh)
    calls = case.registry.calls
    assert sum(item.method == "PATCH" for item in calls) == 1
    assert not any("other.invalid" in item.target for item in calls)
    if fault == "unsettled":
        assert calls[-1].method == "PATCH"
        assert (
            record(case.registry.checkpoint()["failure"])["client_cleanup_complete"]
            is False
        )


@pytest.fixture
def loopback_tls(tmp_path: Path) -> tuple[Path, ssl.SSLContext]:
    """Supply a real TLS peer with a certificate trusted only by the test curl."""
    certificate = tmp_path / "loopback.pem"
    key = tmp_path / "loopback.key"
    # Deliberately public test identity. The key is only used by the loopback peer.
    key.write_text(
        "-----BEGIN PRIVATE KEY-----\n"  # pragma: allowlist secret
        # pragma: allowlist nextline secret
        "MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQg3X0JjHijXWXlYkOt\n"
        # pragma: allowlist nextline secret
        "P1GneCHu55xbVUMibKGL5R4xJ56hRANCAASosYTvjfj7sN7apW+anwK/9NwAo5HM\n"
        # pragma: allowlist nextline secret
        "ypl3G3W0CQL1s1oeJbCBAxfZtvvdzXn3tfA4OIga9NjZ2WkgfgCG9jug\n"
        "-----END PRIVATE KEY-----\n",
        encoding="ascii",
    )
    certificate.write_text(
        "-----BEGIN CERTIFICATE-----\n"
        # pragma: allowlist nextline secret
        "MIIBlTCCATugAwIBAgIUDu7loa7wjiSviOU69DwcLWaE9A8wCgYIKoZIzj0EAwIw\n"
        # pragma: allowlist nextline secret
        "FDESMBAGA1UEAwwJbG9jYWxob3N0MCAXDTIwMDEwMTAwMDAwMFoYDzIxMjAwMTAx\n"
        # pragma: allowlist nextline secret
        "MDAwMDAwWjAUMRIwEAYDVQQDDAlsb2NhbGhvc3QwWTATBgcqhkjOPQIBBggqhkjO\n"
        # pragma: allowlist nextline secret
        "PQMBBwNCAASosYTvjfj7sN7apW+anwK/9NwAo5HMypl3G3W0CQL1s1oeJbCBAxfZ\n"
        # pragma: allowlist nextline secret
        "tvvdzXn3tfA4OIga9NjZ2WkgfgCG9jugo2kwZzAdBgNVHQ4EFgQUDiptrrE6X8ZX\n"
        # pragma: allowlist nextline secret
        "6RmmgiyUurfkBPcwHwYDVR0jBBgwFoAUDiptrrE6X8ZX6RmmgiyUurfkBPcwDwYD\n"
        # pragma: allowlist nextline secret
        "VR0TAQH/BAUwAwEB/zAUBgNVHREEDTALgglsb2NhbGhvc3QwCgYIKoZIzj0EAwID\n"
        # pragma: allowlist nextline secret
        "SAAwRQIhALWoWv1LPE60EJwvrugyD2YH8fni3Y5VejbinaggKZ9HAiAzQHQ9xV45\n"
        # pragma: allowlist nextline secret
        "sgZoZEJlClg5Umg+94c+liNZpXR4zjxuVQ==\n"
        "-----END CERTIFICATE-----\n",
        encoding="ascii",
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate, key)
    return certificate, tls


@contextmanager
def loopback_exchange(
    tls: ssl.SSLContext,
    *,
    reply: bytes,
    hold_open: bool,
    read_body: bool = True,
    method: str = "PATCH",
) -> Iterator[tuple[int, list[bytes]]]:
    """Serve a response on loopback and record the request body read by TLS."""
    stop = threading.Event()
    observed: list[bytes] = []
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(2)

        def serve() -> None:
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(2)
                with (
                    tls.wrap_socket(peer, server_side=True) as session,
                    session.makefile("rb") as stream,
                ):
                    assert stream.readline().startswith(method.encode("ascii") + b" ")
                    length = 0
                    while (line := stream.readline()) not in {b"\r\n", b""}:
                        if line.lower().startswith(b"content-length:"):
                            length = int(line.partition(b":")[2])
                    if read_body:
                        observed.append(stream.read(length))
                    session.sendall(reply)
                    if hold_open:
                        stop.wait(2)
                    else:
                        with suppress(OSError):
                            session.unwrap().close()

        worker = threading.Thread(target=serve)
        worker.start()
        try:
            yield listener.getsockname()[1], observed
        finally:
            stop.set()
            worker.join(3)
            assert not worker.is_alive()


def test_curl_allows_long_budget_for_empty_digest_commit(
    case: Case,
    loopback_tls: tuple[Path, ssl.SSLContext],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reach the real HTTPS peer with the one allowed long request form."""
    certificate, tls = loopback_tls
    target = _LOCATION.removeprefix("https://ghcr.io")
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
    session = _LOCATION.removeprefix("https://ghcr.io")
    targets = {
        "digest": f"{session}&digest={case.prepared.config_blob.digest}",
        "session": session,
        "manifest": f"{_REPOSITORY}/manifests/exact-fixture",
    }
    with pytest.raises(WireError, match="Invalid GHCR request timeout"):
        CurlWire().request(
            method=method, target=targets[route], headers={}, body=body, timeout=timeout
        )


def patch_reply(*, location: str = _LOCATION, range_value: str = "0-10") -> bytes:
    """Declare more response bytes than the peer will send."""
    return (
        "HTTP/1.1 202 Accepted\r\n"
        f"Range: {range_value}\r\nLocation: {location}\r\n"
        "Content-Length: 30\r\n\r\nx"
    ).encode("ascii")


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
        reply = patch_reply(location=_LOCATION.replace("session-7", "session-8"))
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
                _LOCATION.removeprefix("https://ghcr.io"),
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
            assert _LOCATION not in repr(stopped.value)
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
                _LOCATION.removeprefix("https://ghcr.io"),
                headers={
                    "Authorization": f"Bearer {_BEARER}",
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


def test_last_window_does_not_charge_after_range_auth_consumes_slot(case: Case) -> None:
    """A clean boundary stays clean if authorization uses the last range slot."""
    case.clock.current = 7260

    def authorize(operation: str, _timeout: float) -> str:
        if operation == "range-patch":
            case.clock.current += 7
        return _BEARER

    with pytest.raises(WireError, match="No full GHCR work request"):
        case.start(authorize=authorize).publish(fresh=fresh)
    state = case.registry.checkpoint()
    assert state["spent"] == 0
    assert record(state["active"])["phase"] == "open"
    assert not any(item.method == "PATCH" for item in case.registry.calls)


def test_no_range_starts_if_pending_checkpoint_consumes_slot(case: Case) -> None:
    """Do not send or reconcile a range when the durable pending step runs too long."""
    case.clock.current = 7259

    def authorize(operation: str, _timeout: float) -> str:
        if operation == "range-patch":
            active = record(case.registry.checkpoint()["active"])
            if active["phase"] == "patch-pending":
                case.clock.current += 7
        return _BEARER

    with pytest.raises(ResumeError, match="No full GHCR range request fits"):
        case.start(authorize=authorize).publish(fresh=fresh)
    state = case.registry.checkpoint()
    assert state["spent"] == 11
    assert record(state["active"])["phase"] == "patch-pending"
    assert not any(item.method == "PATCH" for item in case.registry.calls)
    assert not any(
        item.method == "GET" and item.target == _LOCATION
        for item in case.registry.calls
    )


def test_authentication_consumes_time_on_the_original_window_clock(case: Case) -> None:
    """Authentication can cost the rest of a window before the first request."""
    case.clock.current = 364
    first = True

    def authorize(_operation: str, _timeout: float) -> str:
        nonlocal first
        if first:
            case.clock.current += 10
            first = False
        return _BEARER

    assert (
        case.start(authorize=authorize).publish(fresh=fresh).digest
        == case.prepared.digest
    )
    assert case.registry.calls[0].at == 400
    assert case.clock.waits == [26]
    assert case.registry.checkpoint()["started"] == 100


@pytest.mark.parametrize(
    ("evidence", "authority", "attempt_scope", "error"),
    [
        ((2700, 2434, 2700), 7500, (2, False), None),
        ((602, 2434, 2700), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2461, 2700), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2671, 2700), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2434, 2699), 7500, (2, False), "Guarded upload evidence"),
        ((7200, 6901, 7200), 7500, (2, False), "Guarded upload evidence"),
        ((2700, 2434, 2700), 7199, (2, False), "Missing fresh exclusive authority"),
        ((7200, 2434, 7200), 7500, (1, False), "Missing fresh exclusive authority"),
        ((2700, 2434, 2700), 7500, (3, False), "settled terminal"),
        ((2700, 2434, 2700), 7500, (3, True), None),
        ((2700, 2434, 2700), 7500, (4, False), "settled terminal"),
        ((2700, 2434, 2700), 7500, (4, True), None),
        ((2700, 2434, 2700), 7500, (4, "missing"), "settled commit-pending"),
        ((2700, 2434, 2700), 7500, (4, "unsettled"), "settled commit-pending"),
    ],
)
def test_guarded_bulk_grant_uses_observed_evidence_and_full_authority(
    case: Case,
    evidence: tuple[int, int, int],
    authority: int,
    attempt_scope: tuple[int, bool | str],
    error: str | None,
) -> None:
    """Allow planning against 45 observed minutes, not against the hard stop."""
    schema, retained = attempt_scope
    lifetime, timing, bearer = evidence
    root = case.registry.directory.parents[2]
    now = int(time.time())
    placement = root / "operator"
    placement.mkdir(mode=0o700)
    histories = []
    for label, failure in [
        ("original", {"type": "DeliveryError"}),
        ("guarded", {"type": "_PushError", "client_cleanup_complete": True}),
    ]:
        receipt = placement / f"{label}.json"
        receipt.write_text(
            json.dumps(
                {
                    "immutable_reference": STOCK_43.reference,
                    "image_id": STOCK_43.image,
                    "immutable_status": "push-unknown",
                    "digest": None,
                    "failure": failure,
                }
            ),
            encoding="utf-8",
        )
        receipt.chmod(0o600)
        histories.append(str(receipt))
    generation = case.registry.directory.parent
    original = generation / ".resumable-43"
    original_receipt = generation / "base-resumable-publication-manifest.json"
    saved: dict[Path, bytes] = {}
    if retained:
        original.mkdir(mode=0o700)
        layer = case.prepared.layers[0]
        saved = {
            original / "layer.gzip": gzip.compress(layer.path.read_bytes(), mtime=0),
            original / "checkpoint.json": json.dumps(
                {
                    "schema": 1,
                    "reference": STOCK_43.reference,
                    "image": case.prepared.config_blob.digest,
                    "descriptors": [
                        item.record() for item in case.prepared.descriptors
                    ],
                    "manifest": {
                        "digest": case.prepared.digest,
                        "size": len(case.prepared.manifest),
                    },
                    "spool": layer.blob.digest,
                    "active": {
                        "digest": layer.blob.digest,
                        "size": layer.blob.size,
                        "offset": 11,
                        "end": 22,
                        "phase": "patch-pending",
                        "location": _LOCATION,
                    },
                    "spent": 22,
                    "verified_commits": [],
                    "binding": None,
                    "manifest_pending": False,
                    "failure": {
                        "operation": "range-patch",
                        "client_cleanup_complete": True,
                    },
                    "remote_cleanup": "unknown",
                }
            ).encode(),
            original_receipt: json.dumps(
                {
                    "immutable_reference": STOCK_43.reference,
                    "image_id": case.prepared.config_blob.digest,
                    "immutable_status": "push-unknown",
                    "status": "failed",
                    "digest": None,
                    "failure": {
                        "client_cleanup_complete": True,
                        "remote_cleanup": "unknown",
                    },
                }
            ).encode(),
        }
        if schema == 4 and retained != "missing":
            followup = generation / ".resumable-43-followup"
            followup.mkdir(mode=0o700)
            prior = record(decode(saved[original / "checkpoint.json"].decode()))
            prior.update(
                prior_checkpoint=digest(
                    json.dumps(prior, sort_keys=True, separators=(",", ":")).encode()
                ),
                spool=None,
                spent=layer.blob.size,
                budget=layer.blob.size + len(case.prepared.manifest),
                missing=[layer.blob.digest],
                checked_layers=[layer.blob.digest],
                active={
                    "phase": "commit-pending",
                    "digest": layer.blob.digest,
                    "size": layer.blob.size,
                    "offset": layer.blob.size,
                    "end": layer.blob.size,
                    "location": _LOCATION,
                },
                failure={
                    "operation": "blob-commit",
                    "client_cleanup_complete": retained != "unsettled",
                },
            )
            saved.update(
                {
                    followup / "checkpoint.json": json.dumps(prior).encode(),
                    generation / "base-resumable-followup-manifest.json": saved[
                        original_receipt
                    ],
                }
            )
        for path, contents in saved.items():
            path.write_bytes(contents)
            path.chmod(0o600)
    grant = placement / "grant.json"
    grant.write_text(
        json.dumps(
            {
                "schema": schema,
                "reference": STOCK_43.reference,
                "image_id": STOCK_43.image,
                "exclusive": True,
                "docker_push_idle": True,
                "daemon_checked_at": now,
                "approved_until": now + authority,
                "authority": "fixture approval",
                "historical_receipts": histories,
                "status_read": schema < 3,
                "cancel": schema < 3,
                "proof": {
                    "lifetime": "fixture",
                    "range": "fixture",
                    "commit": "fixture",
                    "timing": "fixture",
                    "bearer": "fixture",
                    "lifetime_seconds": lifetime,
                    "timing_estimate_seconds": timing,
                    "range_bytes": 4194304,
                    "commit_form": "empty",
                    "bearer_seconds": bearer,
                },
            }
        ),
        encoding="utf-8",
    )
    grant.chmod(0o600)

    def no_auth(_clock: RunClock) -> GitHubLogin:
        pytest.fail("Grant admission alone must not authenticate")

    attempt = resumable_attempt(
        paths=ProjectPaths(root),
        generation=case.registry.directory.parent,
        prepared=case.prepared,
        grant_path=grant,
        encoder=None,
        login=no_auth,
    )
    if error is None:
        with attempt as (admitted, _login):
            assert not admitted.effects_possible
            if schema == 4:
                assert admitted.directory.name == ".resumable-43-commit-slot"
        if retained:
            assert admitted.directory != original
            assert not (admitted.directory / "layer.gzip").exists()
            assert all(
                path.read_bytes() == contents for path, contents in saved.items()
            )
            with (
                pytest.raises(ResumeError, match="does not authorize relaunching"),
                resumable_attempt(
                    paths=ProjectPaths(root),
                    generation=generation,
                    prepared=case.prepared,
                    grant_path=grant,
                    encoder=None,
                    login=no_auth,
                ),
            ):
                pytest.fail("The separately authorized attempt is single-use too")
    else:
        with pytest.raises(ResumeError, match=error), attempt:
            pytest.fail("Insufficient proof or authority cannot open an attempt")
    assert not case.registry.calls


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({}, None),
        ({"schema": 4}, "Missing fresh exclusive authority"),
        ({"schema": 5}, "Missing fresh exclusive authority"),
        ({"cancel": True}, "cannot query or cancel"),
        ({"status_read": True}, "cannot query or cancel"),
        ({"missing_digests": ["different-digest"]}, "pinned missing descriptors"),
        ({"timing": 6901}, "Guarded upload evidence"),
        ({"timing": 2400}, "Guarded upload evidence"),
        ({"blob_timing": "over"}, "Per-blob timing evidence"),
        ({"blob_timing": "absent"}, "Per-blob timing evidence"),
    ],
)
def test_v44_grant_has_isolated_single_use_state_and_conservative_bearer(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
    overrides: dict[str, Json],
    error: str | None,
) -> None:
    """An exact v44 grant cannot borrow a 43.1 scope or assert a longer TTL."""
    layer = case.prepared.layers[0]
    exact = ExactBase(
        reference=_REFERENCE,
        image=case.prepared.config_blob.digest,
        layers=(layer.blob,),
        tar_names=(layer.path.name,),
        manifest_digest=case.prepared.digest,
    )
    monkeypatch.setattr(stock_resume, "STOCK_44", exact)
    root = case.registry.directory.parents[2]
    generation = case.registry.directory.parent
    older = generation / ".resumable-43"
    older.mkdir(mode=0o700)
    old_checkpoint = older / "checkpoint.json"
    old_checkpoint.write_bytes(b"43.1 terminal evidence")
    now = int(time.time())
    grant = root / "v44-grant.json"
    grant.write_text(
        json.dumps(
            {
                "schema": 6,
                "reference": exact.reference,
                "image_id": exact.image,
                "exclusive": True,
                "docker_push_idle": True,
                "daemon_checked_at": now,
                "approved_until": now + 7500,
                "authority": "fixture approval",
                "status_read": False,
                "cancel": False,
                "missing_digests": [exact.image, layer.blob.digest],
                **overrides,
                "proof": {
                    "lifetime": "fixture",
                    "range": "fixture",
                    "commit": "fixture",
                    "timing": "fixture",
                    "bearer": "fixture",
                    "lifetime_seconds": 7200,
                    "bearer_seconds": 7200,
                    "timing_estimate_seconds": overrides.get("timing", 3600),
                    "blob_timing_seconds": {}
                    if overrides.get("blob_timing") == "absent"
                    else {
                        exact.image: 1000,
                        layer.blob.digest: 2701
                        if overrides.get("blob_timing") == "over"
                        else 1500,
                    },
                    "range_bytes": 4194304,
                    "commit_form": "empty",
                },
            }
        ),
        encoding="utf-8",
    )
    grant.chmod(0o600)

    def no_auth(_clock: RunClock) -> GitHubLogin:
        pytest.fail("Local grant admission cannot contact GHCR")

    def select(
        *, v44: bool = True
    ) -> AbstractContextManager[tuple[ResumeAttempt, Callable[[], GitHubLogin]]]:
        return resumable_attempt(
            paths=ProjectPaths(root),
            generation=generation,
            prepared=case.prepared,
            grant_path=grant,
            encoder=None,
            login=no_auth,
            v44=v44,
        )

    directory = generation / ".resumable-44"
    if error is not None:
        with pytest.raises(ResumeError, match=error), select():
            pytest.fail("Insufficient admission opened an attempt")
        assert not directory.exists()
    else:
        with (
            pytest.raises(ResumeError, match="Missing fresh exclusive authority"),
            select(v44=False),
        ):
            pytest.fail("The 44/v3 grant cannot select the 43.1 route")
        with select() as (attempt, _login):
            assert attempt.directory == directory
            assert not attempt.effects_possible
        assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        with (
            pytest.raises(ResumeError, match="does not authorize relaunching"),
            select(),
        ):
            pytest.fail("The v44 grant is spent even without registry effects")
    assert old_checkpoint.read_bytes() == b"43.1 terminal evidence"


@pytest.mark.parametrize(
    "fault",
    ["none", "explicit-expiry", "attempt-deadline", "commit-auth", "commit-unknown"],
)
def test_v44_checks_each_blob_without_assuming_whole_image_bearer_lifetime(
    case: Case, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """An unknown TTL permits fresh checks, not replay or a presumed renewal."""
    root = case.registry.directory.parents[2]
    generation = case.registry.directory.parent
    directory = generation / ".resumable-44"
    layer = case.prepared.layers[0]
    exact = ExactBase(
        reference=_REFERENCE,
        image=case.prepared.config_blob.digest,
        layers=(layer.blob,),
        tar_names=(layer.path.name,),
        manifest_digest=case.prepared.digest,
    )
    case.registry.directory = directory
    case.registry.committed.clear()
    case.registry.next_uploads = [
        case.prepared.config,
        gzip.compress(layer.path.read_bytes(), mtime=0),
    ]
    case.registry.commit_missing = fault == "commit-unknown"
    monkeypatch.setattr(stock_resume, "STOCK_44", exact)
    monkeypatch.setattr(stock_resume, "boot_time", case.clock.read)
    monkeypatch.setattr(
        stock_resume, "time", SimpleNamespace(time=time.time, sleep=case.clock.wait)
    )
    now = int(time.time())
    grant = root / "v44-grant.json"
    grant.write_text(
        json.dumps(
            {
                "schema": 6,
                "reference": exact.reference,
                "image_id": exact.image,
                "exclusive": True,
                "docker_push_idle": True,
                "daemon_checked_at": now,
                "approved_until": now + 7500,
                "authority": "fixture approval",
                "status_read": False,
                "cancel": False,
                "missing_digests": [exact.image, layer.blob.digest],
                "proof": {
                    "lifetime": "fixture",
                    "range": "fixture",
                    "commit": "fixture",
                    "timing": "fixture",
                    "bearer": "fixture",
                    "lifetime_seconds": 2700,
                    "bearer_seconds": 2700,
                    "timing_estimate_seconds": 4200,
                    "blob_timing_seconds": {exact.image: 1000, layer.blob.digest: 1500},
                    "range_bytes": 4194304,
                    "commit_form": "empty",
                },
            }
        ),
        encoding="utf-8",
    )
    grant.chmod(0o600)
    encoder = root / "fixture-encoder"
    encoder.write_text(
        f"#!{sys.executable}\n"
        "import gzip, sys\n"
        "sys.stdout.buffer.write(gzip.compress(sys.stdin.buffer.read(), mtime=0))\n",
        encoding="ascii",
    )
    encoder.chmod(0o700)
    exchanges = 0

    class V44Registry:
        def request(
            self,
            method: str,
            target: str,
            *,
            headers: Mapping[str, str],
            body: bytes,
            timeout: float,
        ) -> Response:
            nonlocal exchanges
            if target.startswith("/token?"):
                exchanges += 1
                assert method == "GET"
                assert not body
                assert headers["Authorization"] == "Basic fixture"
                result: dict[str, Json] = {"token": _BEARER}
                if fault == "explicit-expiry":
                    result["expires_in"] = 3100
                return Response(200, {}, json.dumps(result).encode())
            if method == "POST":
                prior = case.registry.checkpoint()["verified_commits"]
                is_config = case.registry.next_uploads[0] == case.prepared.config
                expected = [] if is_config else [exact.image]
                assert prior == expected
            response = case.registry.request(
                method, target, headers=headers, body=body, timeout=timeout
            )
            if method == "PUT" and "digest=" in target and fault == "commit-auth":
                return Response(401, {})
            return response

    monkeypatch.setattr(stock_resume, "CurlWire", lambda **_kwargs: V44Registry())

    def elapsed_at_next_blob() -> None:
        if case.registry.checkpoint()["verified_commits"] == [exact.image]:
            case.clock.current = 6250 if fault == "attempt-deadline" else 2820

    with resumable_attempt(
        paths=ProjectPaths(root),
        generation=generation,
        prepared=case.prepared,
        grant_path=grant,
        encoder=encoder,
        login=lambda _clock: GitHubLogin("fixture"),
        v44=True,
    ) as (attempt, _login):
        if fault == "none":
            binding = attempt.publish(fresh=elapsed_at_next_blob)
            assert binding.digest == case.prepared.digest
        else:
            error = {
                "explicit-expiry": "bearer cannot cover the next bounded request",
                "attempt-deadline": "does not fit the original attempt deadline",
                "commit-auth": "authorization refused",
                "commit-unknown": "whole-blob response was lost",
            }[fault]
            kind = WireError if fault == "commit-unknown" else ResumeError
            with pytest.raises(kind, match=error):
                attempt.publish(fresh=elapsed_at_next_blob)
    assert exchanges == 1
    writes = [r for r in case.registry.calls if r.method not in {"HEAD", "GET"}]
    assert [r.method for r in writes] == (
        ["POST", "PATCH", "PUT", "POST", "PATCH", "PUT", "PUT"]
        if fault == "none"
        else ["POST", "PATCH", "PUT"]
    )
    checkpoint = case.registry.checkpoint()
    expected_commits = {
        "none": [exact.image, layer.blob.digest],
        "explicit-expiry": [exact.image],
        "attempt-deadline": [exact.image],
        "commit-auth": [],
        "commit-unknown": [],
    }[fault]
    assert checkpoint["verified_commits"] == expected_commits
    assert checkpoint["finish"] == 7300


@pytest.mark.parametrize("fault", ["none", "corrupt", "late-commit"])
def test_new_attempt_borrows_terminal_spool_without_replacing_it(
    case: Case, fault: str
) -> None:
    """The new session starts at zero only if the old commit is still absent."""
    retained = case.registry.directory.with_name("terminal")
    retained.mkdir(mode=0o700)
    layer = case.prepared.layers[0]
    encoded = gzip.compress(layer.path.read_bytes(), mtime=0)
    spool = retained / "layer.gzip"
    spool.write_bytes(encoded if fault != "corrupt" else bytes(len(encoded)))
    spool.chmod(0o600)
    before = spool.read_bytes()
    case.registry.committed = {
        case.prepared.config_blob.digest: case.prepared.config_blob.size
    }
    case.registry.upload = encoded
    attempt = ResumeAttempt(
        directory=case.registry.directory,
        reference=_REFERENCE,
        prepared=case.prepared,
        clock=RunClock(started=100, now=case.clock.read, sleep=case.clock.wait),
        boot="test-boot",
        policy=UploadPolicy(
            range_bytes=11,
            ranged_commit=False,
            status_read=False,
            cancel=False,
            upload_only=layer.blob.digest,
            require_absent=True,
        ),
        encoder=None,
        wire=case.registry,
        authorize=lambda _operation, _timeout: _BEARER,
        prior_spool=TerminalSpool(retained, digest(b"first checkpoint")),
    )
    if fault == "late-commit":

        def finalized_during_staging() -> None:
            case.registry.committed[layer.blob.digest] = layer.blob.size

        with pytest.raises(ResumeError, match="no longer absent"):
            attempt.publish(fresh=finalized_during_staging)
        assert all(item.method in {"GET", "HEAD"} for item in case.registry.calls)
    elif fault == "corrupt":
        with pytest.raises(ValueError, match="not a valid gzip"):
            attempt.publish(fresh=fresh)
        assert all(item.method in {"GET", "HEAD"} for item in case.registry.calls)
    else:
        assert attempt.publish(fresh=fresh).digest == case.prepared.digest
        assert sum(item.method == "POST" for item in case.registry.calls) == 1
        patches = [item.body for item in case.registry.calls if item.method == "PATCH"]
        assert b"".join(patches) == encoded
        commits = [item for item in case.registry.calls if "digest=" in item.target]
        assert [(item.method, item.timeout, item.body) for item in commits] == [
            ("PUT", 240, b""),
        ]
    assert spool.read_bytes() == before
    assert not (attempt.directory / "layer.gzip").exists()


def test_pending_after_interruption_requires_exact_independent_status(
    case: Case,
) -> None:
    """A new client queries the existing session, then continues at the next byte."""
    case.registry.first_patch = "crash"
    with pytest.raises(Interrupted):
        case.start().publish(fresh=fresh)
    assert checkpoint_start(case.registry.directory, "test-boot") == 100
    with pytest.raises(ResumeError, match="clock cannot be verified"):
        checkpoint_start(case.registry.directory, "different-boot")
    case.clock.current = 404
    assert case.start().publish(fresh=fresh).digest == case.prepared.digest
    session_calls = [item for item in case.registry.calls if item.target == _LOCATION]
    assert [item.method for item in session_calls[:3]] == ["PATCH", "GET", "PATCH"]
    assert session_calls[2].body == case.prepared.config[11:22]
    assert sum(item.method == "POST" for item in case.registry.calls) == 1


@pytest.mark.parametrize("fault", ["head", "collision", "missing-layer", "freshness"])
def test_failed_admission_sends_no_body_or_session(case: Case, fault: str) -> None:
    """An immutable collision, stale source, or unverified descriptor won't upload."""
    check: Callable[[], None] = fresh
    if fault == "head":
        case.registry.head_mismatch = True
    if fault == "collision":
        case.registry.manifest = b'{"schemaVersion":2,"other":true}'
    if fault == "missing-layer":
        case.registry.committed.clear()
    if fault == "freshness":

        def refuse() -> None:
            message = "Retained source changed"
            raise ResumeError(message)

        check = refuse
    with pytest.raises(
        (ValueError, ResumeError),
        match=r"digest or length|different manifest|Missing exact layer spool|source",
    ):
        case.start().publish(fresh=check)
    assert all(
        item.method in {"HEAD", "GET"} and not item.body for item in case.registry.calls
    )


def test_guarded_attempt_cannot_upload_a_previously_committed_blob(case: Case) -> None:
    """A missing config refuses even if the authorized layer could be staged."""
    with pytest.raises(ResumeError, match="Previously committed stock descriptor"):
        case.start(upload_only=case.prepared.layers[0].blob.digest).publish(fresh=fresh)
    assert {item.method for item in case.registry.calls} == {"HEAD", "GET"}


def test_capacity_refusal_precedes_staging_or_transport(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An unavailable consuming filesystem budget is not a remote-stage failure."""

    def full(path: Path) -> dict[str, object]:
        return {**storage_observation(path), "available_bytes": 0}

    monkeypatch.setattr(ghcr_inputs, "storage_observation", full)
    with pytest.raises(ValueError, match="Insufficient consuming filesystem"):
        case.start()
    assert not case.registry.calls
    assert list(case.registry.directory.iterdir()) == []


def test_pending_body_charge_cannot_be_reset_on_continuation(case: Case) -> None:
    """An in-flight range cannot disappear from the accounted request bytes."""
    case.registry.first_patch = "crash"
    with pytest.raises(Interrupted):
        case.start().publish(fresh=fresh)
    calls = list(case.registry.calls)
    state = case.registry.checkpoint()
    state["spent"] = 0
    path = case.registry.directory / "checkpoint.json"
    path.write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(
        ResumeError, match="does not account for all attempted request bytes"
    ):
        case.start()
    assert case.registry.calls == calls


def test_wrong_spool_does_not_supply_pinned_bytes(case: Case) -> None:
    """Same-size corruption is refused by verifying the exact spool."""
    layer = case.prepared.layers[0]
    spool = case.registry.directory / "layer.gzip"
    correct = gzip.compress(layer.path.read_bytes(), mtime=0)
    spool.write_bytes(correct)
    spool.chmod(0o600)
    with prepare_layer(
        directory=spool.parent, layer=layer, encoder=None, check=fresh
    ) as stream:
        assert stream.read() == correct
    spool.write_bytes(correct[:-1] + bytes([correct[-1] ^ 1]))
    with pytest.raises(ValueError, match=r"valid gzip stream|exact descriptor"):
        prepare_layer(directory=spool.parent, layer=layer, encoder=None, check=fresh)


def test_existing_binding_does_not_write_and_digest_readback_is_required(
    case: Case,
) -> None:
    """A matching tag alone never supplies the exact manifest acceptance."""
    case.registry.manifest = case.prepared.manifest
    case.registry.committed[case.prepared.config_blob.digest] = len(
        case.prepared.config
    )
    case.registry.manifest_readback = False
    with pytest.raises(ResumeError, match="digest readback is absent"):
        case.start().publish(fresh=fresh)
    assert all(item.method in {"HEAD", "GET"} for item in case.registry.calls)


def test_fixed_clock_has_only_24_work_windows_and_no_new_budget() -> None:
    """Remaining work and settlement are bounded even at the final window edge."""
    source = SimClock()
    clock = RunClock(started=100, now=source.read, sleep=source.wait)
    for window in range(24):
        assert source.current == 100 + 300 * window
        assert clock.request_timeout() == 30
        source.current += 295
        assert clock.request_timeout(settle=True) == 5
        if window < 23:
            assert clock.request_timeout() == 30
    assert source.waits == [5] * 23
    with pytest.raises(WireError, match="No full GHCR work request"):
        clock.request_timeout()
    source.current = 7300
    with pytest.raises(WireError, match="deadline expired"):
        clock.check_settled()
    with pytest.raises(WireError, match="clock is unverifiable"):
        RunClock(started=7301, now=source.read, sleep=source.wait).now()


def test_checkpoint_cannot_inherit_the_larger_deadline(case: Case) -> None:
    """The cap revision cannot extend an earlier attempt's original clock."""
    case.start()
    state = case.registry.checkpoint()
    state["finish"] = 2800
    checkpoint = case.registry.directory / "checkpoint.json"
    original = json.dumps(state)
    checkpoint.write_text(original, encoding="utf-8")
    case.clock.current = 2801
    with pytest.raises(ResumeError, match="checkpoint belongs to a different attempt"):
        case.start()
    assert checkpoint.read_text(encoding="utf-8") == original
    assert not case.registry.calls


@pytest.mark.parametrize(
    "target",
    [
        f"https://other.invalid{_REPOSITORY}/blobs/upload/session-7",
        "https://ghcr.io/v2/dafrenchyman/other-repo/blobs/upload/session-7",
        f"https://ghcr.io{_REPOSITORY}/blobs/upload/../session-7",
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
