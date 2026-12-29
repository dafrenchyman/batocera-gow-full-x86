"""Formatting-preserved beta-template copying and independent semantic admission."""

import json
import tomllib

import pytest

from batocera_gow.host.deployment import registration
from batocera_gow.host.remote_payload.deployment.beta_template import validate_beta_copy
from tests.integration.local.deployment.registration_fixtures import (
    BASE_CREATE,
    BETA_CONFIG,
    BETA_TEMPLATE,
    CONFIG,
    IMAGE,
    LOCAL_BETA_IMAGE,
    NEW_BETA_RUNNER,
    NEW_BETA_TITLE,
)


def test_beta_copy_preserves_current_template_settings_and_original_bytes() -> None:
    """New beta entries copy current settings without inheriting an API identity."""
    result = registration.copy_template_config(
        text=BETA_CONFIG,
        image=LOCAL_BETA_IMAGE,
        template_runner="WolfBatoceraCurrent44",
        runner_name=NEW_BETA_RUNNER,
        title=NEW_BETA_TITLE,
        expected_config=BETA_CONFIG,
    )
    assert result.startswith(CONFIG)
    assert BETA_TEMPLATE in result
    assert "[[profiles]]\nid = 'spectator'\nname = 'Spectator'\n" in result
    before = tomllib.loads(BETA_CONFIG)
    after = tomllib.loads(result)
    beta = next(profile for profile in after["profiles"] if profile["id"] == "beta")
    assert len(beta["apps"]) == 2
    copied = beta["apps"].pop()
    assert after == before
    assert copied == {
        "title": NEW_BETA_TITLE,
        "start_audio_server": False,
        "start_virtual_compositor": True,
        "icon_png_path": "/icons/current-44.png",
        "runner": {
            "type": "docker",
            "name": NEW_BETA_RUNNER,
            "image": LOCAL_BETA_IMAGE,
            "mounts": ["/Media:/userdata/roms:ro", "/Bios:/userdata/bios:ro"],
            "devices": ["/dev/dri:/dev/dri:rwm", "/dev/uinput:/dev/uinput:rwm"],
            "env": [],
            "ports": ["127.0.0.1:8080:8080/tcp"],
            "base_create_json": BASE_CREATE,
        },
    }
    assert "id" not in copied
    assert not {"command", "Cmd", "Entrypoint"} & copied["runner"].keys()
    assert (
        not {"command", "Cmd", "Entrypoint"}
        & json.loads(copied["runner"]["base_create_json"]).keys()
    )


@pytest.mark.parametrize(
    "config",
    [
        CONFIG,
        BETA_CONFIG.replace("id = 'beta'", "id = 'not-beta'"),
        BETA_CONFIG + "\n[[profiles]]\nid = 'beta'\n",
        BETA_CONFIG.replace("name = 'WolfBatoceraCurrent44'", "name = 'Other'"),
        BETA_CONFIG.replace('name = "Desktop"', 'name = "WolfBatoceraCurrent44"'),
        BETA_CONFIG.replace("name = 'WolfBatoceraCurrent44'", "name = 'Other'").replace(
            'name = "Desktop"', 'name = "WolfBatoceraCurrent44"'
        ),
        BETA_CONFIG + BETA_TEMPLATE,
        BETA_CONFIG.replace('title = "Desktop"', f'title = "{NEW_BETA_TITLE}"'),
        BETA_CONFIG.replace('name = "Desktop"', f'name = "{NEW_BETA_RUNNER}"'),
        BETA_CONFIG.replace(
            "title = 'Current Batocera 44'",
            "id = 'api-only-id'\ntitle = 'Current Batocera 44'",
        ),
    ],
)
def test_beta_copy_refuses_missing_ambiguous_or_colliding_identity(config: str) -> None:
    """Neither another profile nor an API-shaped template grants copy admission."""
    with pytest.raises(registration.RegistrationError):
        registration.copy_template_config(
            text=config,
            image=LOCAL_BETA_IMAGE,
            template_runner="WolfBatoceraCurrent44",
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
        )


@pytest.mark.parametrize(
    "config",
    [
        BETA_CONFIG.replace("env = []", "env = ['CUSTOM=1']"),
        BETA_CONFIG.replace("env = []\n", ""),
        BETA_CONFIG.replace("type = 'docker'", "type = 'process'"),
        *[
            BETA_CONFIG.replace("env = []", f"env = []\n{field} = []")
            for field in ("command", "Cmd", "Entrypoint", "entrypoint", "COMMAND")
        ],
        *[
            BETA_CONFIG.replace(
                "base_create_json = '{", f'base_create_json = \'{{"{field}":[],'
            )
            for field in (
                "command",
                "Cmd",
                "Entrypoint",
                "entrypoint",
                "Env",
                "Environment",
            )
        ],
        BETA_CONFIG.replace("base_create_json = '{", "base_create_json = 'not-json{"),
    ],
)
def test_beta_copy_refuses_environment_or_startup_overrides(config: str) -> None:
    """The current template must launch the image without injected startup changes."""
    with pytest.raises(registration.RegistrationError):
        registration.copy_template_config(
            text=config,
            image=LOCAL_BETA_IMAGE,
            template_runner="WolfBatoceraCurrent44",
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
        )


@pytest.mark.parametrize(
    "image",
    [
        "current44:latest",
        IMAGE,
        "sha256:" + "C" * 64,
        "sha256:" + "c" * 63,
        LOCAL_BETA_IMAGE + "\n",
    ],
)
def test_beta_copy_requires_exact_local_image(image: str) -> None:
    """Registry digests and image-like strings cannot select a beta image."""
    with pytest.raises(registration.RegistrationError):
        registration.copy_template_config(
            text=BETA_CONFIG,
            image=image,
            template_runner="WolfBatoceraCurrent44",
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
        )


@pytest.mark.parametrize(
    ("runner_name", "title"),
    [
        ("ForeignRunner", NEW_BETA_TITLE),
        ("WolfBatocera../escape", NEW_BETA_TITLE),
        ("WolfBatoceraé", NEW_BETA_TITLE),
        ("WolfBatocera" + "x" * 117, NEW_BETA_TITLE),
        ("WolfBatoceraCurrent44", NEW_BETA_TITLE),
        (NEW_BETA_RUNNER, ""),
        (NEW_BETA_RUNNER, "   "),
        (NEW_BETA_RUNNER, "x" * 129),
    ],
)
def test_beta_copy_requires_bounded_distinct_project_identity(
    runner_name: str, title: str
) -> None:
    """New runner/home identities cannot escape the admitted project alphabet."""
    with pytest.raises(registration.RegistrationError):
        registration.copy_template_config(
            text=BETA_CONFIG,
            image=LOCAL_BETA_IMAGE,
            template_runner="WolfBatoceraCurrent44",
            runner_name=runner_name,
            title=title,
        )


def test_beta_copy_refuses_changed_expected_source() -> None:
    """A source edit cannot be silently copied over by a stale planned operation."""
    with pytest.raises(registration.RegistrationError):
        registration.copy_template_config(
            text=BETA_CONFIG + "\n# Concurrent change\n",
            image=LOCAL_BETA_IMAGE,
            template_runner="WolfBatoceraCurrent44",
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
            expected_config=BETA_CONFIG,
        )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('name = "Guest"', 'name = "Changed"'),
        ("start_audio_server = false", "start_audio_server = true"),
        ("start_virtual_compositor = true", "start_virtual_compositor = 1"),
        ("env = []", "env = ['INJECT=1']"),
        ("/Media:/userdata/roms:ro", "/Other:/userdata/roms:ro"),
        ("title = 'Current Batocera 44'", "title = 'Changed template'"),
        (NEW_BETA_RUNNER, "WolfBatoceraUnexpected"),
    ],
)
def test_beta_copy_admission_refuses_any_unrelated_semantic_mutation(
    old: str, new: str
) -> None:
    """Independent semantic admission rejects tampering with original or new apps."""
    result = registration.copy_template_config(
        text=BETA_CONFIG,
        image=LOCAL_BETA_IMAGE,
        template_runner="WolfBatoceraCurrent44",
        runner_name=NEW_BETA_RUNNER,
        title=NEW_BETA_TITLE,
    )
    assert old in result
    with pytest.raises(ValueError, match="beyond the expected application append"):
        validate_beta_copy(
            before=BETA_CONFIG,
            after=result.replace(old, new),
            image=LOCAL_BETA_IMAGE,
            template_runner="WolfBatoceraCurrent44",
            runner_name=NEW_BETA_RUNNER,
            title=NEW_BETA_TITLE,
        )
