"""Exact local build admission and private preparation evidence."""

import json
import stat
from pathlib import Path

import pytest

from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.publication.commands import DeliveryError
from batocera_gow.host.remote_payload.contracts import UI_REVISION
from batocera_gow.host.remote_payload.json_data import Json, decode, record
from tests.integration.local.deployment.boundary_fixtures import (
    IMAGE_ID,
    TargetBoundary,
)


def test_local_prepare_uses_exact_image_and_reserves_transfer_space(
    local_remote: tuple[Remote, TargetBoundary, Path],
) -> None:
    """Preparation selects verified worktree identity, never a mutable image tag."""
    instance, target, output = local_remote
    instance.prepare()
    assert target.requests == [
        {
            "action": "prepare",
            "image": IMAGE_ID,
            "roms_root": "/fixture/roms",
            "bios_root": "/fixture/bios",
            "local": True,
            "adapter_revision": "worktree",
            "build_id": "a" * 32,
            "release": "43.1",
            "cpu_variant": "generic",
            "display_backend": "xwayland-openbox",
            "image_id": IMAGE_ID,
            "required_bytes": 1073742070,
        }
    ]
    evidence = output / "remote-preparation.json"
    assert json.loads(evidence.read_text(encoding="utf-8")) == {
        "ui_revision": UI_REVISION,
        "prepared": True,
    }
    assert stat.S_IMODE(evidence.stat().st_mode) == 0o600
    assert not (output / "publication-manifest.json").exists()


@pytest.mark.parametrize("damage", ["inventory", "revision", "tag", "digest"])
def test_invalid_build_evidence_prevents_any_remote_request(
    local_remote: tuple[Remote, TargetBoundary, Path], damage: str
) -> None:
    """Verification, source and image identities are authorization prerequisites."""
    instance, target, output = local_remote
    path = output / "build-manifest.json"
    manifest = record(decode(path.read_text(encoding="utf-8")))
    mutations: dict[str, tuple[str, Json]] = {
        "inventory": ("inventory_verified", False),
        "revision": ("adapter_revision", "invalid"),
        "tag": ("local_image", "batocera-gow-full-experiment:latest"),
        "digest": ("image_id", "sha256:bad"),
    }
    key, value = mutations[damage]
    manifest[key] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DeliveryError):
        instance.inspect()
    assert target.requests == []
    assert not (output / "remote-session.json").exists()


def test_preparation_refuses_unknown_ui_without_recording_success(
    local_remote: tuple[Remote, TargetBoundary, Path],
) -> None:
    """Remote preparation alone cannot bypass native-home compatibility review."""
    instance, target, output = local_remote
    target.response = {"ui_revision": "unrecognized-ui"}
    with pytest.raises(DeliveryError):
        instance.prepare()
    assert len(target.requests) == 1
    assert target.requests[0]["action"] == "prepare"
    assert not (output / "remote-preparation.json").exists()
