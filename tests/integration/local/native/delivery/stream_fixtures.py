"""Real saved-image producers, independent receivers and owned stream inputs."""

import base64
import hashlib
import io
import json
import os
import random
import shutil
import sys
import tarfile
import uuid
import zlib
from collections.abc import Iterator
from pathlib import Path

import pytest

from batocera_gow.host.native.delivery.admission import image_load_phases
from batocera_gow.host.native.transport.ssh import SSHTransport
from batocera_gow.host.qualification.admission import DockerImages
from batocera_gow.host.remote_payload.native import image_receiver as target
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.ssh_config import SSHConfig
from tests.integration.local.native.delivery.archive_fixtures import (
    pax_record,
    plain_layer,
    tar_record,
)
from tests.integration.local.processes.executables import install_executable


@pytest.fixture
def docker_save_child(tmp_path: Path) -> list[str]:
    """Run an executable image producer with binary output and private failures."""
    child = tmp_path / "selected docker.py"
    shutil.copyfile(
        Path(__file__).parent / "executable_fixtures/docker_save_producer.py", child
    )
    return [sys.executable, str(child)]


@pytest.fixture
def docker_archive_child(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> tuple[Path, Path, Path]:
    """Build a genuine one-layer Docker-save tar and an independent load consumer."""
    layer_bytes = io.BytesIO()
    with tarfile.open(fileobj=layer_bytes, mode="w") as layer:
        member = tarfile.TarInfo("usr/bin/fixture")
        payload = b"stock\x00\xffpayload\n"
        if getattr(request, "param", False):
            payload += random.Random(17).randbytes(3 * 1024**2)  # noqa: S311 - nonsecret fixture bytes.
            monkeypatch.setenv("BUILD_FIXTURE_WIDE_ARCHIVE", "1")
        member.size = len(payload)
        member.uid, member.gid, member.mode, member.mtime = 123, 456, 0o751, 1700000123
        layer.addfile(member, io.BytesIO(payload))
        link = tarfile.TarInfo("fixture-link")
        link.type, link.linkname = tarfile.SYMTYPE, "usr/bin/fixture"
        layer.addfile(link)
    layer_data = layer_bytes.getvalue()
    config_data = json.dumps(
        {
            "architecture": "amd64",
            "os": "linux",
            "rootfs": {
                "type": "layers",
                "diff_ids": ["sha256:" + hashlib.sha256(layer_data).hexdigest()],
            },
        }
    ).encode()
    config_name = hashlib.sha256(config_data).hexdigest() + ".json"
    manifest = json.dumps(
        [{"Config": config_name, "RepoTags": [], "Layers": ["layer/layer.tar"]}]
    ).encode()
    source = tmp_path / "original-docker-save.tar"
    with tarfile.open(source, "w") as archive:
        for name, data in (
            ("manifest.json", manifest),
            (config_name, config_data),
            ("layer/layer.tar", layer_data),
        ):
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    receipt = tmp_path / "consumed-docker-save.json"
    child = tmp_path / "docker"
    install_executable(
        Path(__file__).parent / "executable_fixtures/archive_transfer_docker.py", child
    )
    monkeypatch.setenv("BUILD_FIXTURE_ARCHIVE_SOURCE", str(source))
    monkeypatch.setenv("BUILD_FIXTURE_ARCHIVE_RECEIPT", str(receipt))
    monkeypatch.setenv(
        "BUILD_FIXTURE_SELECTED_IMAGE_ID", "sha256:" + config_name.removesuffix(".json")
    )
    return child, source, receipt


@pytest.fixture
def stream_inputs(
    tmp_path: Path,
    docker_archive_child: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[SSHTransport, DockerImages, dict[str, object], Path, Path]]:
    """Supply a genuine metadata-rich saved image and an independently owned home."""
    docker, source, receipt = docker_archive_child
    with tarfile.open(source, "r:") as archive:
        manifest_stream = archive.extractfile("manifest.json")
        assert manifest_stream is not None
        with manifest_stream:
            (manifest,) = json.load(manifest_stream)
        config_stream = archive.extractfile(manifest["Config"])
        assert config_stream is not None
        with config_stream:
            config = json.load(config_stream)
    expected = {
        "Id": "sha256:" + manifest["Config"].removesuffix(".json"),
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": config["rootfs"]["diff_ids"]},
        "Architecture": "amd64",
        "Os": "linux",
    }
    root = tmp_path / "owned"
    root.mkdir()
    state = OwnedState(
        root=root,
        run_id="d" * 32,
        token=uuid.uuid4().hex,
        uid=os.getuid() or 1000,
        gid=os.getgid() or 1000,
    )
    pin = state.allocate()
    ssh = tmp_path / "ssh"
    shutil.copyfile(
        Path(__file__).parents[1] / "transport/executable_fixtures/ssh_payload.py", ssh
    )
    ssh.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    peer = (
        Path(__file__).parent / "executable_fixtures/native_delivery_peer.py"
    ).read_text(encoding="utf-8")

    class FixtureSSH(SSHConfig):
        def argv(self) -> list[str]:
            return [sys.executable, str(ssh), *super().argv()[1:]]

    transport = SSHTransport(FixtureSSH("fixture-only"), peer)
    request: dict[str, object] = {
        "action": "image_stream",
        "image": expected["Id"],
        "image_identity": expected,
        "storage_phases": image_load_phases(target.MAX_IMAGE_BYTES, 262144),
        "wolf_container": "must-not-query",
        "api_socket": "must-not-query",
        "host_root": str(root),
        "case_id": state.run_id,
        "token": state.token,
        "uid": state.uid,
        "gid": state.gid,
        "pin": pin,
    }
    try:
        yield transport, DockerImages([str(docker)]), request, source, receipt
    finally:
        if state.path.exists():
            state.remove(pin)


def adversarial_saved_archive(source: Path, kind: str) -> bytes:
    """Keep real selected config bytes while replacing only format-control records."""
    records: list[bytes] = []
    with tarfile.open(source, "r:") as archive:
        for member in archive:
            stream = archive.extractfile(member)
            assert stream is not None
            with stream:
                data = stream.read()
            if kind == "parents" and member.name == "layer/layer.tar":
                data = plain_layer("a0/b0/file", "a1/b1/file")
            records.append(tar_record(member.name, data))
    if kind == "names":
        records.extend(
            tar_record("m" * 100 + str(index) + ".json", b"{}") for index in range(4)
        )
    elif kind in ("alias", "extensions"):
        replacement = json.dumps(
            [{"Config": "config.json", "Layers": ["compressed.json"]}]
        ).encode()
        records.append(tar_record("compressed.json", zlib.compress(b"\0" * 4096)))
        if kind == "extensions":
            records.append(
                tar_record(
                    "././@LongLink", b"manifest.json\0", tarfile.GNUTYPE_LONGNAME
                )
            )
            records.append(pax_record("path", "innocent.json"))
            records.append(tar_record("manifest.json", replacement))
        else:
            records.append(tar_record("././manifest.json", replacement))
    return b"".join(records) + b"\0" * 1024


def large_checked_frame(transport: SSHTransport) -> bytes:
    """Enlarge JSON whitespace, not executable code, above Linux's argv limit."""
    original = zlib.decompress(
        base64.b64decode(transport.control_prefix()[12:], validate=True)
    )
    padding = bytes(random.Random(17).choices(b" \t\r\n", k=1024 * 1024))  # noqa: S311 - deterministic nonsecret protocol fixture.
    encoded = base64.b64encode(zlib.compress(padding + original))
    frame = b"GOWSRC1\n" + len(encoded).to_bytes(4, "big") + encoded
    assert 128 * 1024 < len(frame) < 1024 * 1024
    return frame
