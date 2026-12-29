"""Effect-free container evidence validation shared by live and retained readers."""

import re
from pathlib import Path

from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.development.snapshot import validate_development_mounts
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.validation.contracts import ValidationSettings
from batocera_gow.runtime.emulators.media.roots import ContentRoots, EffectiveMount
from batocera_gow.runtime.emulators.source_logs import SOURCE_LOG_BYTES, SOURCE_LOG_ROOT
from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
    native_session_command,
)

ENTRYPOINT = [
    "/usr/bin/python3",
    "/opt/gow-full-x86/startup.py",
    "--",
    "/opt/gow-full-x86/entrypoint.sh",
]


def validate_container_process(
    case: NativeCase, container: dict[str, object], *, settings: ValidationSettings
) -> None:
    """Validate effective image, command, namespaces and supervisor capabilities."""
    config, host = (
        record(container.get("Config")),
        record(container.get("HostConfig")),
    )
    state = record(container.get("State"))
    if case.canonical_id is None:
        message = "Canonical integration recipe missing"
        raise NativeError(message)
    expected_command = native_session_command(case.canonical_id)
    if (
        config.get("Entrypoint") != ENTRYPOINT
        or config.get("Cmd") != expected_command
        or container.get("Image") != settings.image
        or state.get("Running") is not True
    ):
        msg = "Effective image/command/supervisor mismatch"
        raise NativeError(msg)
    debug_entries = [
        value
        for value in sequence(config.get("Env", []))
        if text(value).startswith("GOW_DEBUG=")
    ]
    if debug_entries != ["GOW_DEBUG=" + settings.debug]:
        message = "Effective container debug policy differs from selection"
        raise NativeError(message)
    added_caps = [text(v).removeprefix("CAP_") for v in sequence(host.get("CapAdd"))]
    if (
        host.get("Privileged") is not False
        or host.get("PidMode") not in ("", "private")
        or host.get("IpcMode") != "private"
        or host.get("NetworkMode") != "bridge"
        or host.get("ShmSize") != 2 * 1024**3
        or sorted(added_caps) != ["NET_ADMIN", "SYS_NICE", "SYS_PTRACE"]
        or host.get("CapDrop") not in (None, [])
        or host.get("SecurityOpt") not in (None, [], ["no-new-privileges"])
    ):
        msg = "Effective namespace/capability/seccomp/shared-memory mismatch"
        raise NativeError(msg)


def validate_content_mounts(
    case: NativeCase,
    mounts: list[EffectiveMount],
    inspection: dict[str, object],
    *,
    settings: ValidationSettings,
) -> None:
    """Keep shipped content unshadowed and external content read-only."""
    if case.name == "mrboom-mrboom" or settings.roots is None:
        if inspection.get("content_roots") is not None or any(
            Path(mount.destination).is_relative_to("/home/retro/userdata/roms")
            or Path(mount.destination).is_relative_to("/home/retro/userdata/bios")
            for mount in mounts
        ):
            msg = "Shipped MrBoom content is shadowed by an external mount"
            raise NativeError(msg)
    else:
        canonical_roots = record(inspection.get("content_roots"))
        ContentRoots(
            text(canonical_roots.get("roms")), text(canonical_roots.get("bios"))
        ).validate_mounts(mounts)


def validate_container_mounts(
    case: NativeCase,
    inspection: dict[str, object],
    *,
    definition: CaseDefinition | None,
    preflight: dict[str, object],
    settings: ValidationSettings,
) -> None:
    """Require exact homes and read-only content without source shadows."""
    container = record(inspection.get("container"))
    mounts = [EffectiveMount.from_docker(v) for v in sequence(container.get("Mounts"))]
    validate_development_mounts(
        mounts=[record(value) for value in sequence(container.get("Mounts"))],
        expected=settings.development_mounts,
        mode=settings.execution_mode,
    )
    validate_content_mounts(
        case=case, mounts=mounts, inspection=inspection, settings=settings
    )
    home = str(Path(settings.host_root) / "test-runs" / case.case_id)
    for destination, source in (
        ("/home/retro", home),
        ("/run/udev", home + "/udev"),
    ):
        matches = [v for v in mounts if v.destination.rstrip("/") == destination]
        if (
            len(matches) != 1
            or matches[0].kind != "bind"
            or matches[0].source != source
            or matches[0].writable is not True
        ):
            msg = "Automatic native home/udev binding mismatch"
            raise NativeError(msg)
    local_runtime = Path(text(preflight.get("runtime_local")))
    host_runtime = Path(text(preflight.get("runtime_host")))
    fake_udev = [m for m in mounts if m.destination == "/usr/bin/fake-udev"]
    if (
        len(fake_udev) != 1
        or fake_udev[0].source != settings.host_root + "/fake-udev"
        or fake_udev[0].kind != "bind"
    ):
        msg = "Automatic installed fake-udev binding missing or changed"
        raise NativeError(msg)
    for mount in mounts:
        destination = mount.destination.rstrip("/")
        if any(
            item["destination"] == destination for item in settings.development_mounts
        ):
            continue
        if destination == str(SOURCE_LOG_ROOT):
            validate_source_log_mount(
                mount=mount,
                container=container,
                definition=definition,
                settings=settings,
            )
            continue
        if destination in (
            "/home/retro",
            "/run/udev",
            "/home/retro/userdata/roms",
            "/home/retro/userdata/bios",
            "/usr/bin/fake-udev",
        ):
            continue
        if destination == "/usr/nvidia":
            validate_driver_mount(mount, preflight=preflight)
            continue
        target = Path(destination)
        if (
            target.parent == local_runtime
            and re.fullmatch(r"(?:wayland-[0-9]+|pulse-socket)", target.name)
            and mount.kind == "bind"
            and mount.source == str(host_runtime / target.name)
        ):
            continue
        msg = "Unknown effective mount or packaged-source/stock shadow"
        raise NativeError(msg)


def validate_driver_mount(
    mount: EffectiveMount, *, preflight: dict[str, object]
) -> None:
    """Bind the native driver volume to the independently observed source."""
    driver = record(preflight.get("driver_mount"))
    if mount.kind != "volume" or mount.source != driver.get("source"):
        msg = "Native NVIDIA driver volume mismatch"
        raise NativeError(msg)


def validate_source_log_mount(
    mount: EffectiveMount,
    container: dict[str, object],
    *,
    definition: CaseDefinition | None,
    settings: ValidationSettings,
) -> None:
    """Require the declared case's exact bounded source-log tmpfs."""
    declared = record(record(container.get("HostConfig")).get("Tmpfs", {}))
    options = declared.get(str(SOURCE_LOG_ROOT))
    if (
        definition is None
        or not definition.source_log_directories
        or mount.kind != "tmpfs"
        or mount.writable is not True
        or options
        != (
            f"rw,noexec,nosuid,nodev,size={SOURCE_LOG_BYTES},"
            f"uid={settings.uid},gid={settings.gid},mode=0700"
        )
    ):
        message = "Original source logs lack their admitted bounded tmpfs"
        raise NativeError(message)


def validate_container_environment(
    case: NativeCase, config: dict[str, object], *, settings: ValidationSettings
) -> None:
    """Require exact UID/GID and diagnostic permissions without duplicate keys."""
    environment = [text(v) for v in sequence(config.get("Env"))]
    if (
        environment.count("PUID=" + str(settings.uid)) != 1
        or environment.count("PGID=" + str(settings.gid)) != 1
    ):
        msg = "Effective app UID/GID contract mismatch"
        raise NativeError(msg)
    for expected in sequence(record(case.payload.get("runner")).get("env")):
        setting = text(expected)
        key = setting.split("=", 1)[0]
        if [value for value in environment if value.split("=", 1)[0] == key] != [
            setting
        ]:
            msg = "Effective diagnostic permission/evidence environment mismatch"
            raise NativeError(msg)


def validate_container_devices(
    host: dict[str, object], *, preflight: dict[str, object]
) -> None:
    """Validate actual uinput access and the complete native device allowlist."""
    devices = [record(v) for v in sequence(host.get("Devices"))]
    if not any(
        v.get("PathOnHost") == "/dev/uinput"
        and v.get("PathInContainer") == "/dev/uinput"
        and set(text(v.get("CgroupPermissions"))) == set("rwm")
        for v in devices
    ):
        msg = "Effective native input permission missing"
        raise NativeError(msg)
    expected_rules = sorted(text(v) for v in sequence(preflight.get("device_rules")))
    if (
        sorted(text(v) for v in sequence(host.get("DeviceCgroupRules")))
        != expected_rules
    ):
        msg = "Unknown or incomplete native device cgroup rules"
        raise NativeError(msg)
    device_pattern = (
        r"/dev/(?:uinput|input/event[0-9]+|hidraw[0-9]+|"
        r"dri/(?:card[0-9]+|renderD[0-9]+)|"
        r"nvidia(?:[0-9]+|ctl|-modeset|-uvm(?:-tools)?|"
        r"-caps/nvidia-cap[0-9]+))"
    )
    if any(
        v.get("PathOnHost") != v.get("PathInContainer")
        or not re.fullmatch(device_pattern, text(v.get("PathInContainer")))
        or not set(text(v.get("CgroupPermissions"))).issubset(set("rwm"))
        for v in devices
    ):
        msg = "Unknown native device access"
        raise NativeError(msg)
