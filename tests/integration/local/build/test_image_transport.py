"""Exact image transport preserves layer bytes and reports process refusal."""

import hashlib
import json
import os
import sys
import tarfile
from pathlib import Path

import pytest

from batocera_gow.host.build.image import ImagePackager
from tests.integration.local.build.executable_fixtures import FIXTURES


def test_load_stream_keeps_layer_bytes_and_digest(tmp_path: Path) -> None:
    """Docker-save transport embeds the original archive as the sole exact layer."""
    layer = tmp_path / "root.tar"
    layer.write_bytes(b"contractual layer bytes\x00\xff\n")
    saved = tmp_path / "saved.tar"
    reader = FIXTURES / "image_loader.py"
    packager = ImagePackager(
        docker=[sys.executable, str(reader), str(saved)],
        root=tmp_path,
        env=dict(os.environ),
    )
    image = packager.load_layers(
        layers=[layer],
        tag="fixture:exact",
        labels={"identity": "fixture"},
    )
    with tarfile.open(saved) as archive:
        layer_stream = archive.extractfile("layer/layer.tar")
        assert layer_stream is not None
        with layer_stream:
            assert layer_stream.read() == layer.read_bytes()
        manifest_stream = archive.extractfile("manifest.json")
        assert manifest_stream is not None
        with manifest_stream:
            manifest = json.load(manifest_stream)
        assert manifest[0]["Layers"] == ["layer/layer.tar"]
        config_stream = archive.extractfile(manifest[0]["Config"])
        assert config_stream is not None
        with config_stream:
            config_bytes = config_stream.read()
        config = json.loads(config_bytes)
        assert image.image_id == "sha256:" + hashlib.sha256(config_bytes).hexdigest()
        assert config["rootfs"]["diff_ids"] == [
            "sha256:" + hashlib.sha256(layer.read_bytes()).hexdigest()
        ]
        assert config["config"]["Entrypoint"][1] == "/opt/gow-full-x86/startup.py"
        assert config["config"]["Labels"] == {"identity": "fixture"}


def test_loader_failure_cannot_return_success(tmp_path: Path) -> None:
    """A complete consumer drain followed by refusal never yields an image claim."""
    layer = tmp_path / "root.tar"
    layer.write_bytes(b"layer")
    reader = FIXTURES / "image_loader.py"
    packager = ImagePackager(
        docker=[sys.executable, str(reader), "refuse"],
        root=tmp_path,
        env=dict(os.environ),
    )
    with pytest.raises(RuntimeError, match="Docker rejected"):
        packager.load_layers(layers=[layer], tag="fixture:refused", labels={})


def test_ordered_load_reuses_verified_prefix_and_keeps_exact_addition(
    tmp_path: Path,
) -> None:
    """The real stream identifies retained stock and fresh project bytes separately."""
    base = tmp_path / "base.tar"
    project = tmp_path / "project.tar"
    base.write_bytes(b"retained exact protected archive")
    project.write_bytes(b"fresh project archive")
    saved = tmp_path / "saved.tar"
    packager = ImagePackager(
        docker=[sys.executable, str(FIXTURES / "image_loader.py"), str(saved)],
        root=tmp_path,
        env=dict(os.environ),
    )
    base_identity = "sha256:" + hashlib.sha256(base.read_bytes()).hexdigest()
    image = packager.load_layers(
        layers=[base, project],
        tag="fixture:derived",
        labels={},
        verified_prefix=[base_identity],
    )
    assert image.layers == (
        base_identity,
        "sha256:" + hashlib.sha256(project.read_bytes()).hexdigest(),
    )
    with tarfile.open(saved) as archive:
        for index, path in enumerate((base, project)):
            stream = archive.extractfile(f"layer-{index}/layer.tar")
            assert stream is not None
            with stream:
                assert stream.read() == path.read_bytes()
