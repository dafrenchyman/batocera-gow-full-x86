"""Exercise finished-image range upload and aliases at the registry boundary."""

import gzip
import hashlib
import json
import random
from collections.abc import Mapping
from pathlib import Path

import pytest

from batocera_gow.host.publication import application_chunks, operation
from batocera_gow.host.publication.authentication import GitHubLogin
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.publication.ghcr.responses import Response
from batocera_gow.host.publication.records import read_json
from batocera_gow.host.remote_payload.json_data import (
    Json,
    decode,
    record,
    sequence,
    text,
)
from tests.integration.local.publication.registry_fixtures import (
    BUILD_ID,
    LATEST,
    POLICY,
    RegistryFixture,
    write_build,
)

_REPO = "/v2/dafrenchyman/batocera-gow-full-x86"
_REF = "ghcr.io" + _REPO.removeprefix("/v2")
_IMMUTABLE = "batocera-v44-v3-build-" + BUILD_ID


def _digest(data: bytes | bytearray) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class ApplicationRegistry:
    """Model GHCR acknowledgments and immutable/alias visibility independently."""

    def __init__(self, docker: RegistryFixture, *, lose_digest: bool) -> None:
        """Start with no committed candidate blobs or tags."""
        self.docker = docker
        self.lose_digest = lose_digest
        self.blobs: dict[str, bytes] = {}
        self.manifests: dict[str, bytes] = {}
        self.manifest_writes: list[str] = []
        self.ranges: list[int] = []
        self.partial = bytearray()
        self.session = 0

    def request(
        self,
        method: str,
        target: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
        timeout: float,
    ) -> Response:
        """Accept ordered ranges, commit exact bytes, then admit manifest writes."""
        assert 0 < timeout <= 240
        if target.startswith("/token?"):
            assert (
                "scope=repository%3Adafrenchyman/batocera-gow-full-x86%3Apull%2Cpush"
                in target
            )
            assert headers["Authorization"].startswith("Basic ")
            return Response(200, {}, b'{"token":"fixture-bearer","expires_in":3600}')
        assert headers["Authorization"] == "Bearer fixture-bearer"
        name = target.rsplit("/", 1)[-1]
        if method == "HEAD":
            assert target == f"{_REPO}/blobs/{name}"
            blob = self.blobs.get(name)
            if blob is None:
                return Response(404, {})
            return Response(
                200, {"Docker-Content-Digest": name, "Content-Length": str(len(blob))}
            )
        if target.startswith(_REPO + "/manifests/"):
            return self._manifest(method, name, body)
        return self._session(method=method, target=target, headers=headers, body=body)

    def _session(
        self, *, method: str, target: str, headers: Mapping[str, str], body: bytes
    ) -> Response:
        if method == "POST":
            assert target == _REPO + "/blobs/uploads/"
            self.session += 1
            self.partial.clear()
        location = (
            f"https://ghcr.io{_REPO}/blobs/upload/session-{self.session}?opaque=fixture"
        )
        if method == "POST":
            return Response(202, {"Range": "0-0", "Location": location})
        if method == "PATCH":
            assert target == location
            start = len(self.partial)
            assert 0 < len(body) <= 4 * 1024**2
            self.partial.extend(body)
            end = len(self.partial) - 1
            assert headers["Content-Range"] == f"{start}-{end}"
            self.ranges.append(len(body))
            return Response(202, {"Range": f"0-{end}", "Location": location})
        assert method == "PUT"
        digest = _digest(self.partial)
        assert target == location + "&digest=" + digest
        assert not body
        self.blobs[digest] = bytes(self.partial)
        return Response(201, {})

    def _manifest(self, method: str, name: str, body: bytes) -> Response:
        if method == "PUT":
            config = record(decode(body.decode("utf-8")))
            config_digest = text(record(config["config"])["digest"])
            assert config_digest in self.blobs
            assert all(
                text(record(layer)["digest"]) in self.blobs
                for layer in sequence(config["layers"])
            )
            digest = _digest(body)
            self.manifest_writes.append(name)
            self.manifests[name] = self.manifests[digest] = body
            self.docker.registry[f"{_REF}:{name}"] = digest
            self.docker.configs[digest] = config_digest
            return Response(201, {})
        assert method == "GET"
        found = self.manifests.get(name)
        if found is None or (self.lose_digest and name.startswith("sha256:")):
            return Response(404, {})
        return Response(200, {"Docker-Content-Digest": _digest(found)}, found)


def _build(
    *, publisher: operation.Publisher, docker: RegistryFixture, output: Path
) -> tuple[dict[str, Json], bytes, bytes]:
    root = publisher.paths.root
    build = write_build(
        root=root, output=output, registry=docker, profile="batocera-v44-v3"
    )
    layer = random.Random(0).randbytes(4 * 1024**2 + 1024)  # noqa: S311 - reproducible nonsecret payload.
    archive = output / "layer.tar"
    archive.write_bytes(layer)
    diff_id = _digest(layer)
    config = json.dumps({"rootfs": {"type": "layers", "diff_ids": [diff_id]}}).encode()
    (output / "image-config.json").write_bytes(config)
    build.update(
        image_id=_digest(config),
        evidence_root=output.relative_to(root).as_posix(),
        preservation={"report": "inventory-verification.json"},
        composition={
            "layers": [diff_id],
            "archives": [archive.relative_to(root).as_posix()],
        },
    )
    (output / "build-manifest.json").write_text(json.dumps(build), encoding="utf-8")
    return build, config, layer


def _fresh() -> None:
    """The publication stage receives the fixture's already admitted selection."""


@pytest.mark.parametrize(
    "outcome", ["success", "no-immutable-readback", "changed-layer"]
)
def test_chunked_application_only_moves_aliases_after_exact_binding(
    publication: tuple[operation.Publisher, RegistryFixture, Path],
    monkeypatch: pytest.MonkeyPatch,
    outcome: str,
) -> None:
    """Verify original config/layer bytes and forbid alias moves on uncertain upload."""
    publisher, docker, output = publication
    build, config, layer = _build(publisher=publisher, docker=docker, output=output)
    if outcome == "changed-layer":
        (output / "layer.tar").write_bytes(b"changed after the build")
    wire = ApplicationRegistry(docker, lose_digest=outcome == "no-immutable-readback")
    monkeypatch.setattr(application_chunks, "CurlWire", lambda **_options: wire)
    previous_latest = docker.registry[LATEST]
    receipt: dict[str, Json] = {
        key: build[key]
        for key in (
            "release",
            "cpu_variant",
            "display_backend",
            "adapter_revision",
            "source_kind",
            "build_id",
            "input_sha256",
            "input_md5",
            "image_id",
        )
    }
    receipt.update(policy=POLICY, immutable_reference=f"{_REF}:{_IMMUTABLE}")
    with application_chunks.application_lock(publisher.paths) as lock:
        publisher.chunks = application_chunks.ApplicationChunks(
            paths=publisher.paths, login=GitHubLogin("fixture"), lock_fd=lock
        )
        if outcome == "success":
            result = publisher.publish_registry(receipt=receipt, verify_build=_fresh)
            assert result["latest_disposition"] == "updated"
        else:
            with pytest.raises(DeliveryError, match="publication incomplete"):
                publisher.publish_registry(receipt=receipt, verify_build=_fresh)
            assert docker.registry[LATEST] == previous_latest
            saved = read_json(output / "publication-manifest.json")
            assert saved["latest_disposition"] == "untouched"
    assert docker.pushed() == []
    if outcome == "changed-layer":
        assert not wire.blobs
        assert not wire.manifest_writes
        return
    assert wire.blobs[_digest(config)] == config
    manifest = record(decode(wire.manifests[_IMMUTABLE].decode("utf-8")))
    descriptor = record(sequence(manifest["layers"])[0])
    assert gzip.decompress(wire.blobs[text(descriptor["digest"])]) == layer
    assert wire.ranges[1] == 4 * 1024**2
    assert len(wire.ranges) == 3
    assert wire.manifest_writes == (
        [_IMMUTABLE, "batocera-v44-v3", "batocera-v44", "latest"]
        if outcome == "success"
        else [_IMMUTABLE]
    )
