"""Checked stdlib Docker/configuration observation for manual image retirement."""

import json
import os
import re
import stat
import tomllib
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

MAX_RECORD_BYTES = 16 * 1024 * 1024
MAX_RESOURCES = 4096
_MAX_CONFIG_FILES = 256
_IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
_CONTAINER = re.compile(r"[0-9a-f]{64}")
_WOLF_CONFIG = Path("/etc/wolf/cfg")


def object_record(value: object) -> dict[str, object]:
    """Require a complete object at the checked cleanup protocol boundary."""
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        message = "Cleanup observation requires an object"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


def rows(value: object) -> list[dict[str, object]]:
    """Admit a bounded array without silently dropping malformed entries."""
    if not isinstance(value, list) or len(value) > MAX_RESOURCES:
        message = "Cleanup inventory is missing or exceeds its bound"
        raise ValueError(message)
    return [object_record(item) for item in value]


def read_record(path: Path) -> dict[str, object]:
    """Read bounded regular JSON through unchanged no-follow ancestry."""
    return object_record(json.loads(read_regular(path)))


def read_regular(path: Path) -> bytes:
    """Refuse redirected, linked or writable-by-others cleanup inputs."""
    if not path.is_absolute() or ".." in path.parts:
        message = "Cleanup input must be an absolute path"
        raise ValueError(message)
    parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent
            )
            os.close(parent)
            parent = child
        descriptor = os.open(
            path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent
        )
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_nlink != 1
                or before.st_mode & 0o022
                or before.st_size > MAX_RECORD_BYTES
            ):
                message = "Unsafe cleanup input record"
                raise ValueError(message)
            data = stream.read(MAX_RECORD_BYTES + 1)
            after = os.fstat(stream.fileno())
            if (
                _file_identity(before) != _file_identity(after)
                or _file_identity(before)
                != _file_identity(
                    os.stat(path.name, dir_fd=parent, follow_symlinks=False)
                )
                or len(data) > MAX_RECORD_BYTES
            ):
                message = "Cleanup input changed during observation"
                raise ValueError(message)
            return data
    finally:
        os.close(parent)


def _file_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def image_identity(value: Mapping[str, object]) -> dict[str, object]:
    """Keep the entire configuration and ordered intrinsic layer identity."""
    rootfs = object_record(value.get("RootFS"))
    layers = rootfs.get("Layers")
    if (
        not isinstance(value.get("Id"), str)
        or _IMAGE.fullmatch(str(value["Id"])) is None
        or rootfs.get("Type") != "layers"
        or not isinstance(layers, list)
        or any(
            not isinstance(layer, str) or _IMAGE.fullmatch(layer) is None
            for layer in layers
        )
        or any(
            not isinstance(value.get(field), str) or not value.get(field)
            for field in ("Architecture", "Os")
        )
    ):
        message = "Complete exact image identity is unavailable"
        raise ValueError(message)
    return {
        "Id": value["Id"],
        "Config": object_record(value.get("Config")),
        "RootFS": rootfs,
        "Architecture": value.get("Architecture"),
        "Os": value.get("Os"),
    }


def image_references(value: object) -> set[str]:
    """Read explicit image fields from complete configuration and live API data."""
    found: set[str] = set()
    pending = [value]
    visited = 0
    while pending:
        current = pending.pop()
        visited += 1
        if visited > MAX_RESOURCES * 16:
            message = "Configuration reference inventory exceeds its bound"
            raise ValueError(message)
        if isinstance(current, dict):
            if current.get("type") == "docker" and not any(
                isinstance(current.get(key), str) and current.get(key)
                for key in ("image", "Image")
            ):
                msg = "Docker runner has no exact image reference"
                raise ValueError(msg)
            for key, item in current.items():
                if key in ("image", "Image"):
                    if not isinstance(item, str) or not item:
                        message = "Configured image reference is unresolved"
                        raise ValueError(message)
                    found.add(item)
                elif isinstance(item, (dict, list)):
                    pending.append(item)
        elif isinstance(current, list):
            pending.extend(current)
    return found


class DockerResources:
    """Observe actual all-container/config references and remove without force.

    The maintained native endpoint supplies bounded Docker and API callbacks.
    Paths are fixed configuration inputs, never request-selected root programs.
    """

    def __init__(
        self,
        *,
        docker: Callable[..., str],
        api: Callable[[str], dict[str, object]],
        config_directory: Path = _WOLF_CONFIG,
        check_nonuse: Callable[[], None] | None = None,
    ) -> None:
        """Borrow the checked target command boundary and fixed config location."""
        self.docker = docker
        self.api = api
        self.config_directory = config_directory
        self.check_nonuse = check_nonuse

    def _ids(self, resource: str) -> list[str]:
        raw = self.docker(resource, "ls", "--all", "--quiet", "--no-trunc").split()
        if resource == "container" and len(raw) != len(set(raw)):
            msg = "Docker container listing is duplicated"
            raise ValueError(msg)
        values = sorted(set(raw))
        pattern = _IMAGE if resource == "image" else _CONTAINER
        if len(values) > MAX_RESOURCES or any(
            pattern.fullmatch(value) is None for value in values
        ):
            message = "Incomplete Docker resource inventory"
            raise ValueError(message)
        return values

    def _inspect(
        self, resource: str, identifiers: Sequence[str]
    ) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for start in range(0, len(identifiers), 64):
            result.extend(
                rows(
                    json.loads(
                        self.docker(
                            resource, "inspect", *identifiers[start : start + 64]
                        )
                    )
                )
            )
        if sorted(str(item.get("Id")) for item in result) != list(identifiers):
            message = "Docker inspection omitted or duplicated resources"
            raise ValueError(message)
        return result

    @staticmethod
    def _configuration_mount(mount: Mapping[str, object]) -> Path | None:
        destination, source = mount.get("Destination"), mount.get("Source")
        if not isinstance(destination, str) or not destination:
            message = "Container mount destination is unresolved"
            raise ValueError(message)
        path = Path(destination)
        if not path.is_absolute() or destination.startswith("//") or ".." in path.parts:
            message = "Container mount destination is unresolved"
            raise ValueError(message)
        if path in (_WOLF_CONFIG, _WOLF_CONFIG.parent):
            if mount.get("Type") != "bind" or not isinstance(source, str) or not source:
                message = "Wolf on-disk configuration mount is uninspectable"
                raise ValueError(message)
            source_path = Path(source)
            return (
                source_path / _WOLF_CONFIG.name
                if path == _WOLF_CONFIG.parent
                else source_path
            )
        if path in _WOLF_CONFIG.parents:
            message = "Wolf configuration ancestor mount is unresolved"
            raise ValueError(message)
        if path.is_relative_to(_WOLF_CONFIG):
            message = "Wolf configuration subpath mount is unresolved"
            raise ValueError(message)
        return None

    def _wolf_configurations(
        self, containers: Sequence[Mapping[str, object]]
    ) -> tuple[list[Mapping[str, object]], set[Path]]:
        wolves: list[Mapping[str, object]] = []
        directories = {self.config_directory}
        for container in containers:
            config = object_record(container.get("Config"))
            labels = object_record(config.get("Labels") or {})
            name = str(container.get("Name", "")).lstrip("/")
            known = labels.get("com.docker.compose.service") == "wolf" or name in (
                "wolf",
                "wolf-wolf-1",
            )
            matches: set[Path] = set()
            for mount in rows(container.get("Mounts")):
                path = self._configuration_mount(mount)
                if path is not None:
                    matches.add(path)
            if matches and not known:
                message = "Wolf configuration mount has unproven service identity"
                raise ValueError(message)
            if not known:
                continue
            wolves.append(container)
            if len(matches) != 1:
                message = "Wolf on-disk configuration source is unresolved"
                raise ValueError(message)
            directories.update(matches)
        return wolves, directories

    @staticmethod
    def _disk_configuration(
        directory: Path,
    ) -> tuple[set[str], list[dict[str, object]]]:
        references: set[str] = set()
        pins: list[dict[str, object]] = []
        if directory.is_symlink():
            msg = "Wolf configuration directory is redirected"
            raise ValueError(msg)
        if not directory.exists():
            return references, pins
        names = sorted(directory.iterdir())
        if len(names) > _MAX_CONFIG_FILES:
            msg = "Wolf configuration/recovery inventory exceeds its bound"
            raise ValueError(msg)
        for path in names:
            if (
                path.name != "config.toml"
                and not path.name.startswith("config.toml.")
                and not path.name.endswith(".toml")
            ):
                continue
            info = path.lstat()
            data = read_regular(path)
            parsed = tomllib.loads(data.decode("utf-8"))
            references.update(image_references(parsed))
            if _file_identity(info) != _file_identity(path.lstat()):
                msg = "Wolf configuration changed during observation"
                raise ValueError(msg)
            pins.append(
                {
                    "path": str(path),
                    "pin": [
                        info.st_dev,
                        info.st_ino,
                        info.st_size,
                        info.st_mtime_ns,
                        info.st_ctime_ns,
                    ],
                }
            )
        return references, pins

    def _configuration(
        self, containers: Sequence[Mapping[str, object]]
    ) -> tuple[set[str], list[dict[str, object]]]:
        wolves, directories = self._wolf_configurations(containers)
        references: set[str] = set()
        pins: list[dict[str, object]] = []
        for directory in sorted(directories):
            found, observed = self._disk_configuration(directory)
            references.update(found)
            pins.extend(observed)
        if wolves:
            if (
                len(wolves) != 1
                or object_record(wolves[0].get("State")).get("Running") is not True
                or not pins
            ):
                msg = "Effective Wolf configuration is unavailable"
                raise ValueError(msg)
            # Profiles excludes the special Moonlight profile in the actual
            # installed API; apps supplies that separate effective catalogue.
            for endpoint in ("profiles", "apps", "lobbies"):
                current = self.api(endpoint)
                if current.get("success") is not True:
                    msg = "Effective Wolf reference inspection failed"
                    raise ValueError(msg)
                rows(current.get(endpoint))
                references.update(image_references(current))
        return references, pins

    def observe(self) -> dict[str, object]:
        """Return one complete bounded read-only inventory or refuse uncertainty."""
        containers_before, images_before = self._ids("container"), self._ids("image")
        containers = self._inspect("container", containers_before)
        images = self._inspect("image", images_before)
        references, configuration = self._configuration(containers)
        resolved: dict[str, str] = {}
        for reference in sorted(references):
            inspection = rows(json.loads(self.docker("image", "inspect", reference)))
            if len(inspection) != 1:
                message = "Configured/recovery image is unavailable"
                raise ValueError(message)
            resolved[reference] = str(image_identity(inspection[0])["Id"])
        if containers_before != self._ids("container") or images_before != self._ids(
            "image"
        ):
            message = "Docker resources changed during cleanup observation"
            raise ValueError(message)
        for container in containers:
            if (
                not isinstance(container.get("Image"), str)
                or _IMAGE.fullmatch(str(container["Image"])) is None
            ):
                message = "Container image identity is unresolved"
                raise ValueError(message)
        return {
            "complete": True,
            "images": [
                {
                    **image_identity(image),
                    "RepoTags": image.get("RepoTags") or [],
                    "RepoDigests": image.get("RepoDigests") or [],
                    "logical_size": image.get("Size"),
                }
                for image in images
            ],
            "containers": [
                {
                    "Id": item["Id"],
                    "Image": item["Image"],
                    "Mounts": item.get("Mounts"),
                    "State": item.get("State"),
                }
                for item in containers
            ],
            "configured_images": resolved,
            "configuration": configuration,
            "allocated_bytes_reclaimed": None,
        }

    def remove(self, expected: Mapping[str, object]) -> dict[str, object]:
        """Repeat exact identity/reference checks, then issue only ordinary removal.

        The host policy separately establishes build ownership and retained roles.
        This endpoint never stops containers, prunes, forces or reassigns tags.
        """
        wanted = image_identity(expected)
        current = self.observe()
        images = rows(current["images"])
        matching = [image for image in images if image.get("Id") == wanted["Id"]]
        if not matching:
            return {
                "status": "absent",
                "available": False,
                "allocated_bytes_reclaimed": None,
            }
        if (
            len(matching) != 1
            or image_identity(matching[0]) != wanted
            or matching[0].get("RepoTags") != expected.get("RepoTags")
            or matching[0].get("RepoDigests") != expected.get("RepoDigests")
        ):
            message = "Image identity or references changed before removal"
            raise ValueError(message)
        if wanted["Id"] in object_record(current["configured_images"]).values() or any(
            item.get("Image") == wanted["Id"] for item in rows(current["containers"])
        ):
            return {
                "status": "protected",
                "reason": "container-or-configuration",
                "available": True,
            }
        fresh = self.observe()
        fresh_images = [
            image for image in rows(fresh["images"]) if image.get("Id") == wanted["Id"]
        ]
        if (
            len(fresh_images) != 1
            or image_identity(fresh_images[0]) != wanted
            or fresh_images[0].get("RepoTags") != expected.get("RepoTags")
            or fresh_images[0].get("RepoDigests") != expected.get("RepoDigests")
        ):
            msg = "Image changed at final retirement boundary"
            raise ValueError(msg)
        if wanted["Id"] in object_record(fresh["configured_images"]).values() or any(
            item.get("Image") == wanted["Id"] for item in rows(fresh["containers"])
        ):
            return {
                "status": "protected",
                "reason": "container-or-configuration",
                "available": True,
            }
        if self.check_nonuse is not None:
            self.check_nonuse()
        self.docker("image", "rm", "--no-prune", str(wanted["Id"]))
        available = str(wanted["Id"]) in self._ids("image")
        return {
            "status": "retired" if not available else "partial",
            "available": available,
            "allocated_bytes_reclaimed": None,
        }
