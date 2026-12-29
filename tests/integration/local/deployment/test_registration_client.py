"""Host registration uses real transforms and the modeled target transaction."""

import json
import tomllib
from pathlib import Path

import pytest

from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.deployment.evidence import DeliverySelection
from batocera_gow.host.deployment.operation import Remote
from batocera_gow.host.publication.commands import DeliveryError, SystemRunner
from batocera_gow.host.remote_payload.contracts import UI_REVISION
from batocera_gow.host.remote_payload.deployment.activation import activate_config
from batocera_gow.host.remote_payload.deployment.activity import require_idle
from batocera_gow.host.remote_payload.json_data import Json, record, text
from batocera_gow.runtime.emulators.media.roots import ContentRoots
from tests.integration.local.deployment.registration_fixtures import CONFIG, OLD_APP
from tests.integration.local.publication.receipts import (
    publication_build,
    publication_receipt,
)


def test_remote_registration_uses_real_transform_and_transaction(
    tmp_path: Path,
) -> None:
    """Transport replacement preserves the actual host transform/activation behavior."""
    (tmp_path / ".git").mkdir()
    paths = ProjectPaths(tmp_path)
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    publication = publication_receipt(revision="a" * 40, digest="sha256:" + "a" * 64)
    (output / "build-manifest.json").write_text(
        json.dumps(publication_build(publication)), encoding="utf-8"
    )
    (output / "publication-manifest.json").write_text(
        json.dumps(publication), encoding="utf-8"
    )
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    restarts: list[str] = []
    baseline = record(tomllib.loads(CONFIG))

    def transport(request: dict[str, Json]) -> dict[str, Json]:
        if request["action"] == "read-registration":
            return {
                "config": path.read_text(encoding="utf-8"),
                "owned": False,
                "ui_revision": UI_REVISION,
                "profiles": baseline,
                "service": {"fixture": "managed-service-caller"},
            }
        assert request["action"] == "activate"
        changed = activate_config(
            path,
            text(request["expected_config"]),
            text(request["config"]),
            lambda: require_idle([], [], []),
            lambda: restarts.append("wolf.service"),
            lambda _active: None,
        )
        profiles = record(tomllib.loads(path.read_text(encoding="utf-8")))
        for data in (baseline, profiles):
            profile_items = data["profiles"]
            assert isinstance(profile_items, list)
            for profile in profile_items:
                assert isinstance(profile, dict)
                app_items = profile.get("apps", [])
                assert isinstance(app_items, list)
                for app in app_items:
                    assert isinstance(app, dict)
                    app.pop("start_audio_server", None)
        return {
            "config": path.read_text(encoding="utf-8"),
            "profiles": profiles,
            "changed": changed,
        }

    Remote(
        transport=transport,
        paths=paths,
        runner=SystemRunner(paths, {}),
        content_roots=ContentRoots("/ROMs", "/ROMs/bioses"),
    ).register()
    assert restarts == ["wolf.service"]
    assert OLD_APP in path.read_text(encoding="utf-8")
    assert (
        json.loads((output / "remote-registration.json").read_text(encoding="utf-8"))[
            "registered"
        ]
        is True
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "failed"),
        ("inventory_verified", False),
        ("release", "42"),
        ("image_id", "sha256:123"),
        ("local_image", "foreign:latest"),
    ],
)
def test_local_deployment_rejects_invalid_build_evidence(
    tmp_path: Path, field: str, value: Json
) -> None:
    """Invalid local provenance cannot bypass publication by selecting local mode."""
    (tmp_path / ".git").mkdir()
    output = tmp_path / "output/gow-full-x86"
    output.mkdir(parents=True)
    manifest: dict[str, Json] = {
        "schema": 2,
        "source_kind": "git",
        "build_id": "6" * 32,
        "status": "success",
        "inventory_verified": True,
        "release": "43.1",
        "cpu_variant": "generic",
        "display_backend": "xwayland-openbox",
        "adapter_revision": "a" * 40,
        "image_id": "sha256:" + "b" * 64,
        "local_image": "batocera-gow-full-experiment:batocera-v43.1-generic-build-"
        + "6" * 32,
    }
    manifest[field] = value
    (output / "build-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    paths = ProjectPaths(tmp_path)
    operator = Remote(
        transport=lambda request: {},  # noqa: ARG005 - Keep protocol keyword.
        paths=paths,
        runner=SystemRunner(paths, {}),
        content_roots=ContentRoots("/ROMs", "/ROMs/bioses"),
        selection=DeliverySelection(local=True),
    )
    with pytest.raises(DeliveryError):
        operator.image()
