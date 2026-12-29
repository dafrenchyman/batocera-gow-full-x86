"""Ordinary application insertion, ownership and immutable image admission."""

import json
import tomllib

import pytest

from batocera_gow.host.deployment import registration
from batocera_gow.host.remote_payload.contracts import REPOSITORY, TITLE
from tests.integration.local.deployment.registration_fixtures import (
    CONFIG,
    IMAGE,
    MOUNTS,
    OLD_APP,
)


def test_insertion_preserves_unrelated_bytes_profiles_and_capabilities() -> None:
    """Only the owned app is added, retaining unrelated original TOML verbatim."""
    result = registration.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    assert OLD_APP in result
    before, after = tomllib.loads(CONFIG), tomllib.loads(result)
    assert registration.without_experiment(before) == registration.without_experiment(
        after
    )
    app = next(profile for profile in after["profiles"] if profile["id"] == "user")[
        "apps"
    ][-1]
    host = json.loads(app["runner"]["base_create_json"])["HostConfig"]
    assert host["IpcMode"] == "private"
    assert host["Privileged"] is False
    assert app["start_audio_server"] is True
    assert app["start_virtual_compositor"] is True
    assert app["runner"]["mounts"] == MOUNTS


def test_owned_idempotence_and_local_update_preserve_other_apps() -> None:
    """An owned app can update to a verified local identity without duplication."""
    initial = registration.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    assert (
        registration.transform_config(initial, IMAGE, mounts=MOUNTS, owned=True)
        == initial
    )
    local = "sha256:" + "b" * 64
    result = registration.transform_config(initial, local, mounts=MOUNTS, owned=True)
    assert OLD_APP in result
    assert registration.without_experiment(
        tomllib.loads(initial)
    ) == registration.without_experiment(tomllib.loads(result))
    apps = [
        app
        for profile in tomllib.loads(result)["profiles"]
        for app in profile.get("apps", [])
        if registration.experiment(app)
    ]
    assert len(apps) == 1
    assert apps[0]["runner"]["image"] == local


@pytest.mark.parametrize(
    "image",
    [
        "batocera-gow-full-experiment:latest",
        REPOSITORY + ":latest",
        "ghcr.io/dafrenchyman/batocera-gow@sha256:" + "b" * 64,
        "ghcr.io/dafrenchyman/batocera-gow-full-experiment@sha256:" + "b" * 64,
    ],
)
def test_registration_refuses_mutable_or_foreign_images(image: str) -> None:
    """Only the dedicated immutable registry image or exact local ID is permitted."""
    with pytest.raises(registration.RegistrationError):
        registration.transform_config(CONFIG, image, mounts=MOUNTS)


@pytest.mark.parametrize(
    ("config", "owned"),
    [
        (CONFIG.replace('title = "Desktop"', f'title = "{TITLE}"'), True),
        (CONFIG + '\n[[profiles]]\nid="user"\n', False),
    ],
)
def test_profile_and_identity_collisions_refuse_mutation(
    config: str, *, owned: bool
) -> None:
    """A reserved title in another profile and duplicated user profile both fail."""
    with pytest.raises(registration.RegistrationError):
        registration.transform_config(config, IMAGE, mounts=MOUNTS, owned=owned)


def test_unowned_existing_app_and_changed_source_are_refused() -> None:
    """Neither identical content nor caller configuration grants missing ownership."""
    initial = registration.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    with pytest.raises(registration.RegistrationError):
        registration.transform_config(initial, IMAGE, mounts=MOUNTS)
    with pytest.raises(registration.RegistrationError):
        registration.transform_config(
            CONFIG, IMAGE, mounts=MOUNTS, expected_config="changed"
        )
