"""Preservation, ownership and activation behavior at real filesystem boundaries."""

import json
import os
import stat
import tomllib
from pathlib import Path

import pytest

from batocera_gow.host import registration as reg
from batocera_gow.host.common import ProjectPaths
from batocera_gow.host.publish import DeliveryError, SystemRunner
from batocera_gow.host.remote import DeliverySelection, Remote
from batocera_gow.host.remote_payload.activation import activate_config
from batocera_gow.host.remote_payload.activity import ActivityError, require_idle
from batocera_gow.host.remote_payload.beta_template import validate_beta_copy
from batocera_gow.host.remote_payload.contracts import REPOSITORY, TITLE, UI_REVISION
from batocera_gow.host.remote_payload.json_data import Json, record, text
from batocera_gow.runtime.mounted_media import ContentRoots
from tests.integration.local.publication_fixtures import (
    publication_build,
    publication_receipt,
)

IMAGE = REPOSITORY + "@sha256:" + "a" * 64
MOUNTS = [
    "/ROMs:/home/retro/userdata/roms:ro",
    "/ROMs/bioses:/home/retro/userdata/bios:ro",
]
OLD_APP = """[[profiles.apps]]
# Keep the existing library exactly as it was.
title = "Batocera"
start_audio_server = true
[profiles.apps.runner]
type = "docker"
name = "Batocera"
image = "ghcr.io/dafrenchyman/batocera-gow:latest"
mounts = ["/ROMs:/userdata/roms:ro", "/ROMs/bioses:/userdata/bios:ro"]
"""
CONFIG = (
    """# Pairing settings must not be backed up or rewritten.
uuid = "fixture-not-a-secret"
[[profiles]]
id = "moonlight"
name = "Moonlight"
[[profiles.apps]]
title = "Desktop"
[profiles.apps.runner]
type = "docker"
name = "Desktop"
image = "desktop:latest"

[[profiles]]
id = "user"
name = "User"
"""
    + OLD_APP
    + """
[[profiles]]
id = "guest"
name = "Guest"
"""
)
_BASE_CREATE = (
    '{"HostConfig":{"IpcMode":"host","ShmSize":4294967296,'
    '"CapAdd":["SYS_NICE"]},"WorkingDir":"/opt/current"}'
)
BETA_TEMPLATE = (
    """[[profiles.apps]]
# Current beta settings, not the generic user's defaults.
title = 'Current Batocera 44'
start_audio_server = false
start_virtual_compositor = true
icon_png_path = '/icons/current-44.png'
[profiles.apps.runner]
type = 'docker'
name = 'WolfBatoceraCurrent44'
image = 'current44:latest'
mounts = ['/Media:/userdata/roms:ro', '/Bios:/userdata/bios:ro']
devices = ['/dev/dri:/dev/dri:rwm', '/dev/uinput:/dev/uinput:rwm']
env = []
ports = ['127.0.0.1:8080:8080/tcp']
"""
    "base_create_json = '" + _BASE_CREATE + "'\n"
)
BETA_CONFIG = (
    CONFIG
    + """
[[profiles]]
id = 'beta'
name = 'Beta'
"""
    + BETA_TEMPLATE
    + """
[[profiles]]
id = 'spectator'
name = 'Spectator'
"""
)
LOCAL_BETA_IMAGE = "sha256:" + "c" * 64
NEW_BETA_RUNNER = "WolfBatoceraFresh44"
NEW_BETA_TITLE = "Fresh Batocera 44 beta"


def test_beta_copy_preserves_current_template_settings_and_original_bytes() -> None:
    """New beta entries copy current settings without inheriting an API identity."""
    result = reg.copy_template_config(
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
            "base_create_json": _BASE_CREATE,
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
    with pytest.raises(reg.RegistrationError):
        reg.copy_template_config(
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
    with pytest.raises(reg.RegistrationError):
        reg.copy_template_config(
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
    with pytest.raises(reg.RegistrationError):
        reg.copy_template_config(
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
    with pytest.raises(reg.RegistrationError):
        reg.copy_template_config(
            text=BETA_CONFIG,
            image=LOCAL_BETA_IMAGE,
            template_runner="WolfBatoceraCurrent44",
            runner_name=runner_name,
            title=title,
        )


def test_beta_copy_refuses_changed_expected_source() -> None:
    """A source edit cannot be silently copied over by a stale planned operation."""
    with pytest.raises(reg.RegistrationError):
        reg.copy_template_config(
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
    result = reg.copy_template_config(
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


def test_insertion_preserves_unrelated_bytes_profiles_and_capabilities() -> None:
    """Only the owned app is added, retaining unrelated original TOML verbatim."""
    result = reg.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    assert OLD_APP in result
    before, after = tomllib.loads(CONFIG), tomllib.loads(result)
    assert reg.without_experiment(before) == reg.without_experiment(after)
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
    initial = reg.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    assert reg.transform_config(initial, IMAGE, mounts=MOUNTS, owned=True) == initial
    local = "sha256:" + "b" * 64
    result = reg.transform_config(initial, local, mounts=MOUNTS, owned=True)
    assert OLD_APP in result
    assert reg.without_experiment(tomllib.loads(initial)) == reg.without_experiment(
        tomllib.loads(result)
    )
    apps = [
        app
        for profile in tomllib.loads(result)["profiles"]
        for app in profile.get("apps", [])
        if reg.experiment(app)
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
    with pytest.raises(reg.RegistrationError):
        reg.transform_config(CONFIG, image, mounts=MOUNTS)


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
    with pytest.raises(reg.RegistrationError):
        reg.transform_config(config, IMAGE, mounts=MOUNTS, owned=owned)


def test_unowned_existing_app_and_changed_source_are_refused() -> None:
    """Neither identical content nor caller configuration grants missing ownership."""
    initial = reg.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    with pytest.raises(reg.RegistrationError):
        reg.transform_config(initial, IMAGE, mounts=MOUNTS)
    with pytest.raises(reg.RegistrationError):
        reg.transform_config(CONFIG, IMAGE, mounts=MOUNTS, expected_config="changed")


@pytest.mark.parametrize(
    ("sessions", "lobbies", "containers"),
    [
        ([{"paused": True}], [], []),
        ([], [{"id": "open"}], []),
        ({"error": True}, [], []),
        ([], {"success": False}, []),
        (
            [],
            [],
            [
                {
                    "Name": "/Steam_12345678-1234-1234-1234-123456789abc",
                    "State": {"Running": True},
                }
            ],
        ),
        ([], [], [{"Name": "/Batocera_123456789", "State": {"Paused": True}}]),
    ],
)
def test_idle_refuses_busy_or_unknown_observations(
    sessions: object, lobbies: object, containers: list[object]
) -> None:
    """Unknown API state and either app runner identity cannot be treated as idle."""
    with pytest.raises(ActivityError):
        require_idle(sessions, lobbies, containers)
    require_idle({"sessions": []}, {"lobbies": []}, [])


def test_activation_atomically_preserves_metadata_without_private_backup(
    tmp_path: Path,
) -> None:
    """Replace the inode while preserving owner, permissions and extended attributes."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    path.chmod(0o640)
    os.setxattr(path, "user.gow-test", b"retained")
    before = path.stat()
    ownership: list[bool] = []
    restarts: list[str] = []
    new = reg.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    assert activate_config(
        path,
        CONFIG,
        new,
        lambda: None,
        lambda: restarts.append("wolf.service"),
        ownership.append,
    )
    after = path.stat()
    assert before.st_ino != after.st_ino
    assert (after.st_uid, after.st_gid, stat.S_IMODE(after.st_mode)) == (
        before.st_uid,
        before.st_gid,
        0o640,
    )
    assert os.getxattr(path, "user.gow-test") == b"retained"
    assert path.read_text(encoding="utf-8") == new
    assert restarts == ["wolf.service"]
    assert ownership == [False, True]
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("concurrent", [False, True])
def test_final_idle_or_concurrent_edit_blocks_activation(
    tmp_path: Path, *, concurrent: bool
) -> None:
    """A final idle refusal or changed source leaves activation effects untouched."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    count = 0
    restarts: list[bool] = []
    ownership: list[bool] = []

    def idle() -> None:
        nonlocal count
        count += 1
        if concurrent:
            path.write_text(CONFIG + "# Concurrent edit\n", encoding="utf-8")
        elif count == 2:
            message = "new lobby"
            raise RuntimeError(message)

    with pytest.raises(RuntimeError):
        activate_config(
            path,
            CONFIG,
            "new",
            idle,
            lambda: restarts.append(True),
            ownership.append,
        )
    assert path.read_text(encoding="utf-8") == CONFIG + (
        "# Concurrent edit\n" if concurrent else ""
    )
    assert restarts == []
    assert ownership == []


def test_restart_failure_records_unactivated_state_and_allows_retry(
    tmp_path: Path,
) -> None:
    """Failed restart records inactive state; retry preserves identical bytes."""
    path = tmp_path / "config.toml"
    path.write_text(CONFIG, encoding="utf-8")
    new = reg.transform_config(CONFIG, IMAGE, mounts=MOUNTS)
    ownership: list[bool] = []

    def broken() -> None:
        message = "restart failed"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError):
        activate_config(path, CONFIG, new, lambda: None, broken, ownership.append)
    assert path.read_text(encoding="utf-8") == new
    assert ownership == [False]
    inode = path.stat().st_ino
    assert not activate_config(
        path,
        new,
        new,
        lambda: None,
        lambda: None,
        ownership.append,
        retry_restart=True,
    )
    assert path.stat().st_ino == inode
    assert ownership == [False, True]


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
