"""Independent modeled upload state and requests with synthetic credentials."""

import stat
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from batocera_gow.host.publication.ghcr.inputs import PreparedBase
from batocera_gow.host.publication.ghcr.responses import Response, WireError
from batocera_gow.host.remote_payload.json_data import Json, decode, record, sequence

from .values import BEARER, LOCATION, REPOSITORY, digest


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
        self.location = LOCATION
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
        assert BEARER not in content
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
        assert headers["Authorization"] == f"Bearer {BEARER}"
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
            assert target == f"{REPOSITORY}/blobs/uploads/"
            assert body == b""
            assert headers["Content-Length"] == "0"
            assert record(self.checkpoint()["active"])["phase"] == "opening"
            if self.next_uploads:
                self.upload = self.next_uploads.pop(0)
                self.partial.clear()
                self.location = LOCATION.replace(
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
