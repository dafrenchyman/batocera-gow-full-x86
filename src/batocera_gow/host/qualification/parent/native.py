"""Exact native daemon, candidate, GPU and readonly source admission."""

import json
import os
import re
import shlex
import shutil
import stat
import subprocess
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.development.remote import admit_snapshot_mounts
from batocera_gow.host.qualification.parent.contracts import (
    record,
    strings,
)
from batocera_gow.host.qualification.parent.process import (
    ParentOperationError,
    command,
    json_command,
)


def installed_driver(docker: list[str], wolf_name: str) -> Path:
    """Resolve the one live Wolf-selected installed driver volume."""
    inspected = json_command(docker, ["inspect", wolf_name])
    if not isinstance(inspected, list) or len(inspected) != 1:
        message = "Ambiguous native Wolf"
        raise ValueError(message)
    wolf = record(inspected[0])
    if record(wolf.get("State")).get("Running") is not True:
        message = "Native Wolf is not running"
        raise ValueError(message)
    environment = dict(
        value.split("=", 1)
        for value in strings(record(wolf.get("Config")).get("Env"))
        if "=" in value
    )
    volume_name = environment.get("NVIDIA_DRIVER_VOLUME_NAME", "")
    if re.fullmatch(r"[A-Za-z0-9_.-]+", volume_name) is None:
        message = "Installed NVIDIA driver volume missing"
        raise ValueError(message)
    volumes = json_command(docker, ["volume", "inspect", volume_name])
    if not isinstance(volumes, list) or len(volumes) != 1:
        message = "Ambiguous installed NVIDIA driver volume"
        raise ValueError(message)
    driver_source = Path(str(record(volumes[0]).get("Mountpoint", "")))
    if not driver_source.is_absolute() or not driver_source.is_dir():
        message = "Installed NVIDIA driver source missing"
        raise ValueError(message)
    return driver_source


def native_arguments(docker: list[str], request: dict[str, object]) -> list[str]:
    """Derive only the selected GPU pair, installed driver and normal fake-udev bind."""
    render = Path(str(request.get("render_node", "")))
    host_root = Path(str(request.get("host_root", "")))
    wolf_name = str(request.get("wolf_container", ""))
    if (
        re.fullmatch(r"/dev/dri/renderD[0-9]+", str(render)) is None
        or not host_root.is_absolute()
        or ".." in host_root.parts
        or re.fullmatch(r"[A-Za-z0-9_.-]+", wolf_name) is None
        or not stat.S_ISCHR(render.stat().st_mode)
    ):
        message = "Invalid selected native target"
        raise ValueError(message)
    device = (Path("/sys/class/drm") / render.name / "device").resolve(strict=True)
    cards = [
        Path("/dev/dri") / path.name
        for path in Path("/sys/class/drm").glob("card[0-9]*")
        if re.fullmatch(r"card[0-9]+", path.name)
        and (path / "device").resolve(strict=True) == device
    ]
    if len(cards) != 1 or not stat.S_ISCHR(cards[0].stat().st_mode):
        message = "Selected primary/render GPU pair missing"
        raise ValueError(message)
    driver_source = installed_driver(docker, wolf_name)
    fake_udev = host_root / "fake-udev"
    if not fake_udev.is_file():
        message = "Installed fake-udev missing"
        raise ValueError(message)
    arguments: list[str] = []
    nodes = [*cards, render, *sorted(Path("/dev").glob("nvidia*"))]
    for node in nodes:
        if (
            node in cards
            or node == render
            or re.fullmatch(r"nvidia(?:[0-9]+|ctl|-modeset|-uvm(?:-tools)?)", node.name)
        ):
            if not stat.S_ISCHR(node.stat().st_mode):
                message = "Native GPU node is not a character device"
                raise ValueError(message)
            arguments.extend(["--device", str(node)])
    arguments.extend(
        [
            "--mount",
            f"type=bind,src={driver_source},dst=/usr/nvidia,readonly",
            "--mount",
            f"type=bind,src={fake_udev},dst=/usr/bin/fake-udev,readonly",
        ]
    )
    return arguments


def parent_development_arguments(environment: Mapping[str, str]) -> list[str]:
    """Build consumer-only code arguments from the admitted driver environment."""
    mode = environment.get("GOW_PARENT_INPUT_MODE", "packaged")
    identifier = environment.get("GOW_PARENT_INPUT_DEVELOPMENT_SNAPSHOT", "")
    value = json.loads(environment.get("GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS", "[]"))
    if not isinstance(value, list) or mode not in ("packaged", "development"):
        message = "Invalid parent development configuration"
        raise ValueError(message)
    arguments = ["-e", "GOW_INTEGRATION_MODE=" + mode]
    if mode == "packaged":
        if value or identifier:
            message = "Packaged parent execution refuses development source"
            raise ValueError(message)
        return arguments
    if re.fullmatch(r"[a-f0-9]{32}", identifier) is None or not value:
        message = "Explicit parent development snapshot required"
        raise ValueError(message)
    for item in value:
        mount = record(item)
        source, destination = mount.get("source"), mount.get("destination")
        if (
            not isinstance(source, str)
            or not isinstance(destination, str)
            or mount.get("mode") != "ro"
            or not Path(source).is_absolute()
            or Path(destination).parent != Path("/opt/gow-full-x86")
            or any(char in source + destination for char in (",", ":", "\n", "\x00"))
        ):
            message = "Unsafe parent development mount"
            raise ValueError(message)
        arguments.extend(
            ("--mount", "type=bind,src=" + source + ",dst=" + destination + ",readonly")
        )
    arguments.extend(("-e", "GOW_DEVELOPMENT_SNAPSHOT=" + identifier))
    return arguments


def validate_parent_development(
    container: Mapping[str, object], environment: Mapping[str, str]
) -> None:
    """Admit actual readonly consumer code mounts before any input actions."""
    parent_development_arguments(environment)
    expected = json.loads(environment.get("GOW_PARENT_INPUT_DEVELOPMENT_MOUNTS", "[]"))
    raw_mounts = container.get("Mounts")
    if not isinstance(raw_mounts, list):
        message = "Actual parent mount visibility is unavailable"
        # Missing serialized observation is malformed data, not API type misuse.
        raise ValueError(message)  # noqa: TRY004
    mounts = [
        record(value)
        for value in raw_mounts
        if Path(str(record(value).get("Destination", "/"))).is_relative_to(
            "/opt/gow-full-x86"
        )
        or Path(str(record(value).get("Destination", "/"))) == Path("/opt")
    ]
    if len(mounts) != len(expected) or any(
        not any(
            mount.get("Type") == "bind"
            and mount.get("RW") is False
            and mount.get("Source") == item["source"]
            and mount.get("Destination") == item["destination"]
            for mount in mounts
        )
        for item in expected
    ):
        message = "Actual parent consumer code mounts differ from coherent snapshot"
        raise ValueError(message)


def driver_docker() -> str:
    """Pin the existing native root daemon and an absolute Nix CLI closure.

    Other endpoints/closures are unsupported, not silently redirected to the
    default socket or a different image. The driver alone binds /nix/store.
    """
    if any(
        os.environ.get(key)
        for key in (
            "DOCKER_HOST",
            "DOCKER_CONTEXT",
            "DOCKER_TLS_VERIFY",
            "DOCKER_CERT_PATH",
        )
    ):
        message = "Native parent-input Docker endpoint override unsupported"
        raise ValueError(message)
    configured = shlex.split(os.environ.get("DOCKER", "docker"))
    prefix = configured[2:] if configured[:2] == ["sudo", "-n"] else configured
    found = shutil.which("docker")
    if len(prefix) != 1 or found is None:
        message = "Native default Docker prefix unavailable"
        raise ValueError(message)
    executable = Path(found).resolve(strict=True)
    selected = shutil.which(prefix[0])
    if (
        selected is None
        or Path(selected).resolve(strict=True) != executable
        or not executable.is_relative_to("/nix/store")
    ):
        message = "Native parent-input Docker CLI closure unsupported"
        raise ValueError(message)
    command([str(executable)], ["--version"])
    return str(executable)


def require_candidate(docker: list[str], image: str, build_id: str) -> None:
    """Check the exact immutable candidate and its normal selected runtime labels."""
    inspection = json_command(docker, ["image", "inspect", image])
    if not isinstance(inspection, list) or len(inspection) != 1:
        message = "Exact native candidate missing"
        raise ValueError(message)
    observed = record(inspection[0])
    labels = record(record(observed.get("Config")).get("Labels"))
    expected = {
        "org.opencontainers.image.version": "44",
        "io.gow.full-x86.cpu-variant": "v3",
        "io.gow.full-x86.display-backend": "stock-labwc",
        "io.gow.full-x86.build-id": build_id,
    }
    if observed.get("Id") != image or any(
        labels.get(key) != value for key, value in expected.items()
    ):
        message = "Wrong native parent-input candidate"
        raise ValueError(message)


def prepare_parent_driver(
    request: dict[str, object],
    *,
    image: str,
    build_id: str,
) -> tuple[list[str], list[dict[str, str]], list[str]]:
    """Admit the exact daemon, image, source mounts and native prerequisites."""
    try:
        executable = driver_docker()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failed_operation = "resolve-parent-docker"
        raise ParentOperationError(failed_operation, {}) from error
    docker = [executable]
    require_candidate(docker, image, build_id)
    development = admit_snapshot_mounts(
        host_root=Path(str(request.get("host_root", ""))),
        mode=request.get("execution_mode", "packaged"),
        identifier=request.get("development_snapshot"),
        mounts=request.get("development_mounts", []),
    )
    try:
        arguments = native_arguments(docker, request)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failed_operation = "derive-parent-native-arguments"
        raise ParentOperationError(
            failed_operation,
            {
                "operands": {
                    key: request.get(key)
                    for key in ("render_node", "host_root", "wolf_container")
                },
            },
        ) from error
    return docker, development, arguments
