#!/usr/bin/env python3
"""Consume a compressed Docker-save archive and verify its stock metadata."""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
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
        contents = member_bytes(layer, member.name)
        if os.environ.get("BUILD_FIXTURE_WIDE_ARCHIVE"):
            assert contents.startswith(b"stock\x00\xffpayload\n")
        else:
            assert contents == b"stock\x00\xffpayload\n"
        link = layer.getmember("fixture-link")
        assert link.issym()
        assert link.linkname == "usr/bin/fixture"


def main() -> None:
    """Use per-test source/receipt paths while preserving the real Docker argv."""
    if sys.argv[1:] == ["ps", "-aq", "--no-trunc"]:
        return
    if sys.argv[1:3] == ["image", "inspect"]:
        saved = json.loads(
            Path(os.environ["BUILD_FIXTURE_ARCHIVE_RECEIPT"]).read_text(
                encoding="utf-8"
            )
        )
        sys.stdout.write(json.dumps([saved["identity"]]) + "\n")
        return
    if sys.argv[1:3] == ["image", "save"]:
        sys.stderr.write(os.environ.get("BUILD_FIXTURE_SAVE_STDERR", ""))
        assert sys.argv[3:] == [os.environ["BUILD_FIXTURE_SELECTED_IMAGE_ID"]]
        time.sleep(float(os.environ.get("BUILD_FIXTURE_SAVE_START_DELAY", "0")))
        with Path(os.environ["BUILD_FIXTURE_ARCHIVE_SOURCE"]).open("rb") as source:
            shutil.copyfileobj(source, sys.stdout.buffer)
        if delay := os.environ.get("BUILD_FIXTURE_SAVE_EXIT_DELAY"):
            sys.stdout.flush()
            sys.stderr.flush()
            os.close(1)
            os.close(2)
            time.sleep(float(delay))
        return
    assert sys.argv[1:] == ["image", "load"]
    sys.stderr.write(os.environ.get("BUILD_FIXTURE_LOAD_STDERR", ""))
    if os.environ.get("BUILD_FIXTURE_ESCAPE_LOAD"):
        subprocess.run(  # noqa: S603 - test-owned helper path and marker are explicit fixture inputs.
            [
                sys.executable,
                os.environ["BUILD_FIXTURE_ESCAPE_HELPER"],
                os.environ["BUILD_FIXTURE_ESCAPE_LOAD"],
            ],
            check=True,
        )
    time.sleep(float(os.environ.get("BUILD_FIXTURE_LOAD_READ_DELAY", "0")))
    raw = sys.stdin.buffer.read()
    time.sleep(float(os.environ.get("BUILD_FIXTURE_LOAD_DELAY", "0")))
    if os.environ.get("BUILD_FIXTURE_LOAD_FAILURE"):
        sys.stderr.write("original-private-load-failure\n")
        raise SystemExit(19)
    verify_archive(raw)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        (manifest,) = json.loads(member_bytes(archive, "manifest.json"))
        data = member_bytes(archive, manifest["Config"])
        config = json.loads(data)
    image = {
        "Id": "sha256:" + hashlib.sha256(data).hexdigest(),
        "Config": config.get("config", {}),
        "RootFS": {
            "Type": config["rootfs"]["type"],
            "Layers": config["rootfs"]["diff_ids"],
        },
        "Architecture": config["architecture"],
        "Os": config["os"],
    }
    Path(os.environ["BUILD_FIXTURE_ARCHIVE_RECEIPT"]).write_text(
        json.dumps(
            {
                "identity": image,
                "raw_bytes": len(raw),
            }
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
