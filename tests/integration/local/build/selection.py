"""Read selected build payloads and assert their exact image-preservation evidence."""

import hashlib
import json
from pathlib import Path

from batocera_gow.host.build.operation import Build
from batocera_gow.host.output.records import evidence_directory, read_record


def selected_payload(build: Build) -> tuple[dict[str, object], Path]:
    """Read only the durably selected normal-build artifact."""
    manifest = read_record(build.output / "build-manifest.json")
    artifact = manifest["artifact"]
    assert isinstance(artifact, dict)
    return manifest, build.root / str(artifact["path"])


def assert_image_preservation(build: Build, manifest: dict[str, object]) -> Path:
    """Check selected image/configuration preservation and return its evidence."""
    preservation = manifest["preservation"]
    assert isinstance(preservation, dict)
    result = preservation["result"]
    assert isinstance(result, dict)
    assert result["share_verified"] is True
    directory = evidence_directory(build.root, build.output / "build-manifest.json")
    report = directory / str(preservation["report"])
    encoded_config = report.with_name("image-config.json").read_bytes()
    assert (
        "sha256:" + hashlib.sha256(encoded_config).hexdigest() == manifest["image_id"]
    )
    metadata = result["archive_metadata"]
    assert isinstance(metadata, dict)
    assert metadata["image"] == manifest["image_id"]
    assert metadata["build_id"] == manifest["build_id"]
    assert metadata["diff_ids"] == json.loads(encoded_config)["rootfs"]["diff_ids"][-3:]
    assert read_record(report)["archive_metadata"] == metadata
    return directory
