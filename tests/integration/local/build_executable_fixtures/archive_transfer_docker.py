#!/usr/bin/env python3
"""Consume a compressed Docker-save archive and verify its stock metadata."""

import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
from pathlib import Path


def member_bytes(archive: tarfile.TarFile, name: str) -> bytes:
    """Read a required regular archive member without extracting its path."""
    stream = archive.extractfile(name)
    assert stream is not None
    with stream:
        return stream.read()


def verify_archive(raw: bytes) -> None:
    """Check independent config, digest, layer content and metadata expectations."""
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        (manifest,) = json.loads(member_bytes(archive, "manifest.json"))
        assert manifest["RepoTags"] == []
        assert manifest["Layers"] == ["layer/layer.tar"]
        config_data = member_bytes(archive, manifest["Config"])
        expected_config_name = hashlib.sha256(config_data).hexdigest() + ".json"
        assert manifest["Config"] == expected_config_name
        config = json.loads(config_data)
        assert config["architecture"] == "amd64"
        assert config["os"] == "linux"
        layer_data = member_bytes(archive, "layer/layer.tar")
        assert config["rootfs"] == {
            "type": "layers",
            "diff_ids": ["sha256:" + hashlib.sha256(layer_data).hexdigest()],
        }
    with tarfile.open(fileobj=io.BytesIO(layer_data), mode="r:") as layer:
        assert layer.getnames() == ["usr/bin/fixture", "fixture-link"]
        member = layer.getmember("usr/bin/fixture")
        assert (member.uid, member.gid, member.mode, member.mtime) == (
            123,
            456,
            0o751,
            1700000123,
        )
        assert member_bytes(layer, member.name) == b"stock\x00\xffpayload\n"
        link = layer.getmember("fixture-link")
        assert link.issym()
        assert link.linkname == "usr/bin/fixture"


def main() -> None:
    """Use per-test source/receipt paths while preserving the real Docker argv."""
    if sys.argv[1:3] == ["image", "save"]:
        assert sys.argv[3:] == ["sha256:" + "a" * 64]
        with Path(os.environ["BUILD_FIXTURE_ARCHIVE_SOURCE"]).open("rb") as source:
            shutil.copyfileobj(source, sys.stdout.buffer)
        return
    assert sys.argv[1:] == ["image", "load"]
    encoded = sys.stdin.buffer.read()
    raw = gzip.decompress(encoded)
    verify_archive(raw)
    Path(os.environ["BUILD_FIXTURE_ARCHIVE_RECEIPT"]).write_text(
        json.dumps(
            {
                "encoded_sha256": hashlib.sha256(encoded).hexdigest(),
                "encoded_bytes": len(encoded),
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
            }
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
