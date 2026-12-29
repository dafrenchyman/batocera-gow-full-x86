"""Nonforce target image removal with complete fresh consumer visibility."""

import json
from pathlib import Path

import pytest

from batocera_gow.common.records import NativeError
from batocera_gow.host.output.image_target import DockerResources


@pytest.mark.parametrize("consumer", ["configuration", "stopped"])
def test_target_nonforce_preserves_configured_and_stopped_consumers(
    tmp_path: Path, consumer: str
) -> None:
    """Ordinary target removal preserves configured and stopped consumers."""
    image = {
        "Id": "sha256:" + "a" * 64,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }
    config = tmp_path / "cfg"
    config.mkdir()
    path = config / "config.toml"
    configuration = (
        '[runner]\nimage="production:current"\n' if consumer == "configuration" else ""
    )
    path.write_text(configuration, encoding="utf-8")
    calls: list[tuple[str, ...]] = []

    def docker(*args: str) -> str:
        calls.append(args)
        if args[:2] == ("container", "ls"):
            return "f" * 64 if consumer == "stopped" else ""
        if args[:2] == ("image", "ls"):
            return str(image["Id"])
        if args[:2] == ("image", "inspect"):
            return json.dumps([image])
        if args[:2] == ("container", "inspect"):
            return json.dumps(
                [
                    {
                        "Id": "f" * 64,
                        "Image": image["Id"],
                        "Name": "/foreign-stopped",
                        "State": {"Running": False},
                        "Config": {"Labels": {}},
                        "Mounts": [],
                    }
                ]
            )
        pytest.fail("Destructive command must not be reached")

    resources = DockerResources(
        docker=docker, api=lambda _endpoint: {}, config_directory=config
    )
    result = resources.remove(image)
    assert result["status"] == "protected"
    assert path.read_text(encoding="utf-8") == configuration
    assert not any(call[:2] == ("image", "rm") for call in calls)


@pytest.mark.parametrize(
    ("late_consumer", "dependent"), [(False, False), (True, False), (False, True)]
)
def test_target_fresh_references_preserve_new_stopped_consumer_before_nonforce_remove(
    tmp_path: Path, *, late_consumer: bool, dependent: bool
) -> None:
    """Fresh stopped consumers and daemon dependency refusal both preserve images."""
    image = {
        "Id": "sha256:" + "a" * 64,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }
    present = True
    calls: list[tuple[str, ...]] = []
    observations = 0

    def docker(*args: str) -> str:
        nonlocal present, observations
        calls.append(args)
        if args[:2] == ("container", "ls"):
            observations += 1
            return "f" * 64 if late_consumer and observations > 2 else ""
        if args[:2] == ("image", "ls"):
            return str(image["Id"]) if present else ""
        if args[:2] == ("image", "inspect"):
            return json.dumps([image])
        if args[:2] == ("container", "inspect"):
            return json.dumps(
                [
                    {
                        "Id": "f" * 64,
                        "Image": image["Id"],
                        "Name": "/new-stopped",
                        "State": {"Running": False},
                        "Config": {"Labels": {}},
                        "Mounts": [],
                    }
                ]
            )
        if args == ("image", "rm", "--no-prune", image["Id"]):
            if dependent:
                message = "fixture Docker dependency refusal"
                raise NativeError(message)
            present = False
            return ""
        pytest.fail("Unexpected fixture Docker effect")

    target = DockerResources(
        docker=docker,
        api=lambda _endpoint: {},
        config_directory=tmp_path / "absent-cfg",
    )
    if dependent:
        with pytest.raises(NativeError, match="fixture Docker dependency refusal"):
            target.remove(image)
    else:
        assert target.remove(image)["status"] == (
            "protected" if late_consumer else "retired"
        )
    assert present is (late_consumer or dependent)
    assert [call for call in calls if call[:2] == ("image", "rm")] == (
        [] if late_consumer else [("image", "rm", "--no-prune", image["Id"])]
    )


def test_target_partial_container_visibility_refuses_without_delete(
    tmp_path: Path,
) -> None:
    """Missing container inspection is not evidence of non-use."""
    identifier = "f" * 64
    image = {
        "Id": "sha256:" + "a" * 64,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }

    def docker(*args: str) -> str:
        if args[:2] == ("container", "ls"):
            return identifier
        if args[:2] == ("image", "ls"):
            return str(image["Id"])
        if args[:2] == ("container", "inspect"):
            return "[]"
        pytest.fail("Incomplete inspection must refuse before image effects")

    target = DockerResources(
        docker=docker,
        api=lambda _endpoint: {},
        config_directory=tmp_path / "absent-cfg",
    )
    with pytest.raises(ValueError, match="omitted"):
        target.remove(image)


@pytest.mark.parametrize(
    "mode",
    [
        "custom",
        "known",
        "wolf-parent",
        "subpath",
        "volume",
        "etc-ancestor",
        "root-ancestor",
    ],
)
def test_target_configuration_identity_is_complete_or_explicitly_unknown(
    tmp_path: Path, mode: str
) -> None:
    """Unknown Wolf config consumers refuse; known effective apps preserve images."""
    identifier = "sha256:" + "a" * 64
    image: dict[str, object] = {
        "Id": identifier,
        "Config": {},
        "RootFS": {"Type": "layers", "Layers": ["sha256:" + "b" * 64]},
        "Architecture": "amd64",
        "Os": "linux",
        "RepoTags": [],
        "RepoDigests": [],
    }
    wolf_image = {**image, "Id": "sha256:" + "f" * 64}
    images = {identifier: image, str(wolf_image["Id"]): wolf_image}
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "config.toml").write_text("[metadata]\nfixture=true\n", encoding="utf-8")
    destination = {
        "wolf-parent": "/etc/wolf",
        "subpath": "/etc/wolf/cfg/config.toml",
        "etc-ancestor": "/etc",
        "root-ancestor": "/",
    }.get(mode, "/etc/wolf/cfg")
    container: dict[str, object] = {
        "Id": "c" * 64,
        "Image": wolf_image["Id"],
        "Name": "/wolf" if mode in ("known", "wolf-parent", "volume") else "/custom",
        "Config": {"Labels": {}},
        "State": {"Running": True},
        "Mounts": [
            {
                "Type": "volume" if mode == "volume" else "bind",
                "Source": str(cfg.parent if mode == "wolf-parent" else cfg),
                "Destination": destination,
            }
        ],
    }

    def docker(*args: str) -> str:
        if args[:2] == ("container", "ls"):
            return str(container["Id"])
        if args[:2] == ("container", "inspect"):
            return json.dumps([container])
        if args[:2] == ("image", "ls"):
            return " ".join(images)
        if args[:2] == ("image", "inspect"):
            return json.dumps([images[value] for value in args[2:]])
        pytest.fail("Referenced or unknown configuration must not reach image removal")

    def api(endpoint: str) -> dict[str, object]:
        return {
            "success": True,
            endpoint: [{"runner": {"type": "docker", "image": identifier}}]
            if endpoint == "apps"
            else [],
        }

    resources = DockerResources(
        docker=docker, api=api, config_directory=tmp_path / "absent-default"
    )
    if mode in ("known", "wolf-parent"):
        assert resources.remove(image)["status"] == "protected"
    else:
        reason = {
            "custom": "unproven service identity",
            "subpath": "subpath mount",
            "volume": "uninspectable",
            "etc-ancestor": "ancestor mount",
            "root-ancestor": "ancestor mount",
        }[mode]
        with pytest.raises(ValueError, match=reason):
            resources.remove(image)
    assert identifier in images
