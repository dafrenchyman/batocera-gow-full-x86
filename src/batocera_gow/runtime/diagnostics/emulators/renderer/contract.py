"""Strict private DuckStation provider evidence, independent of verbose logging.

The records establish loaded-object provenance and actor/device correlation.
They do not establish atomic snapshots or exclusive execution by any provider.
"""

from collections.abc import Mapping
from pathlib import PurePosixPath

PROVIDER_CONTRACT_VERSION = 1
PROVIDER_CASE_CONTRACT_VERSION = 2
_MAX_RECORDS = 16384
_MAX_CAUSES = 8
_IDENTITY_FIELDS = 2
_BOOT_ID_LENGTH = 36
_VISUAL_ARGV_FIELDS = 7


class ProviderError(RuntimeError):
    """Required provider acquisition or retained evidence is unavailable."""


def provider_failure(operation: str, error: BaseException) -> dict[str, object]:
    """Retain the original bounded private exception chain and OS operands."""

    def describe(cause: BaseException) -> dict[str, object]:
        facts: dict[str, object] = {
            "class": type(cause).__name__,
            "message": str(cause)[:65536],
            "errno": cause.errno if isinstance(cause, OSError) else None,
        }
        if isinstance(cause, OSError):
            facts["filename"] = (
                str(cause.filename)[:4096] if cause.filename is not None else None
            )
            facts["filename2"] = (
                str(cause.filename2)[:4096] if cause.filename2 is not None else None
            )
        notes = getattr(cause, "__notes__", None)
        if isinstance(notes, list):
            facts["notes"] = [
                note[:8192] for note in notes[:8] if isinstance(note, str)
            ]
        return facts

    result = {"operation": operation, **describe(error)}
    chain: list[dict[str, object]] = []
    current = error.__cause__ or (
        error.__context__ if not error.__suppress_context__ else None
    )
    seen = {id(error)}
    while current is not None and id(current) not in seen and len(chain) < _MAX_CAUSES:
        seen.add(id(current))
        chain.append(describe(current))
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    if chain:
        result["causes"] = chain
    return result


def record(value: object) -> dict[str, object]:
    """Require a JSON object without coercing malformed producer values."""
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Provider evidence requires an object"
        raise ProviderError(message)
    return value


def rows(value: object) -> list[object]:
    """Require a bounded JSON array before walking private observations."""
    if not isinstance(value, list) or len(value) > _MAX_RECORDS:
        message = "Provider evidence requires a bounded array"
        raise ProviderError(message)
    return value


def integer(value: object, *, minimum: int = 0) -> int:
    """Reject booleans, missing identities and invalid kernel integers."""
    if type(value) is not int or value < minimum:
        message = "Provider evidence requires an exact kernel integer"
        raise ProviderError(message)
    return value


def identity(value: object) -> tuple[int, int]:
    """Read an actual filesystem device/inode pair, allowing device zero."""
    values = rows(value)
    if len(values) != _IDENTITY_FIELDS:
        message = "Provider backing identity is incomplete"
        raise ProviderError(message)
    return integer(values[0]), integer(values[1], minimum=1)


def clock(value: object) -> dict[str, object]:
    """Require a named kernel clock domain, never cross-container subtraction."""
    result = record(value)
    boot = result.get("boot_id")
    if (
        result.get("name") != "CLOCK_MONOTONIC"
        or not isinstance(boot, str)
        or len(boot) != _BOOT_ID_LENGTH
    ):
        message = "Provider clock domain is unavailable"
        raise ProviderError(message)
    identity(result.get("time_namespace"))
    return result


def _actor(value: object) -> dict[str, object]:
    actor = record(value)
    for name in ("pid", "start", "parent"):
        integer(actor.get(name), minimum=1)
    for name in ("pid_namespace", "mount_namespace", "executable"):
        identity(actor.get(name))
    return actor


def validate_actor_receipt(value: object) -> dict[str, object]:
    """Admit an early original game pin, not a metadata/version helper."""
    receipt = record(value)
    if receipt.get("schema") != PROVIDER_CONTRACT_VERSION:
        message = "Unknown DuckStation provider contract"
        raise ProviderError(message)
    actor = _actor(receipt.get("actor"))
    launcher = _actor(receipt.get("launcher"))
    clock(receipt.get("clock"))
    integer(receipt.get("observed_ns"), minimum=1)
    media = receipt.get("media")
    media_identity = receipt.get("media_identity")
    argv = rows(receipt.get("argv"))
    launch_argv = rows(receipt.get("launcher_argv"))
    selected = receipt.get("renderer")
    if (
        not isinstance(media, str)
        or not media.startswith("/")
        or not isinstance(media_identity, str)
        or not media_identity
        or selected not in ("OpenGL", "Vulkan")
        or actor["parent"] != launcher["pid"]
        or integer(actor["start"]) < integer(launcher["start"])
        or actor["pid_namespace"] != launcher["pid_namespace"]
        or actor["mount_namespace"] != launcher["mount_namespace"]
        or len(argv) not in (5, 7)
        or argv[-4:] != ["-batch", "-nogui", "--", media]
        or (
            len(argv) == _VISUAL_ARGV_FIELDS
            and (
                selected != "OpenGL"
                or argv[1] != "-visual"
                or not isinstance(argv[2], str)
                or not argv[2].startswith("0x")
            )
        )
        or not argv
        or not isinstance(argv[0], str)
        or not launch_argv
        or not all(isinstance(item, str) for item in launch_argv)
    ):
        message = "Provider pin is not the selected stock game actor"
        raise ProviderError(message)
    for option, expected in (
        ("-system", "psx"),
        ("-emulator", "duckstation"),
        ("-core", "duckstation"),
        ("-rom", media),
    ):
        if launch_argv.count(option) != 1:
            message = "Provider stock launch ancestry is ambiguous"
            raise ProviderError(message)
        index = launch_argv.index(option)
        if index + 1 >= len(launch_argv) or launch_argv[index + 1] != expected:
            message = "Provider stock launch/media ancestry differs"
            raise ProviderError(message)
    if receipt.get("launch_route") not in ("stock-configgen", "stock-batocera-launch"):
        message = "Provider stock launch route is unavailable"
        raise ProviderError(message)
    event = receipt.get("game_start")
    if receipt.get("launch_route") == "stock-batocera-launch":
        start = record(event)
        if (
            start.get("status") != "pending"
            or start.get("event") != "gameStart"
            or start.get("arguments")
            != ["gameStart", "psx", "duckstation", "duckstation", media]
            or record(start.get("launcher")).get("pid") != launcher["pid"]
            or record(start.get("launcher")).get("start") != launcher["start"]
        ):
            message = "Provider stock gameStart receipt differs"
            raise ProviderError(message)
    elif event is not None:
        message = "Legacy provider cannot invent a native gameStart receipt"
        raise ProviderError(message)
    return receipt


def _mapped_object(item: object) -> tuple[tuple[int, int], bool]:
    """Validate one retained mapped backing and its distinct source identity."""
    obj = record(item)
    mapped = identity(obj.get("maps_identity"))
    if (
        identity(obj.get("map_files_identity")) != mapped
        or identity(obj.get("actor_root_identity")) != mapped
    ):
        message = "Provider mapped backing identity differs"
        raise ProviderError(message)
    mount = record(obj.get("mount"))
    integer(mount.get("id"), minimum=1)
    if not all(
        isinstance(mount.get(key), str) and mount[key]
        for key in ("root", "point", "filesystem", "source")
    ):
        message = "Provider mount provenance is incomplete"
        raise ProviderError(message)
    source = record(obj.get("source"))
    if source.get("kind") == "injected":
        if identity(source.get("identity")) != mapped:
            message = "Provider injected-source identity differs"
            raise ProviderError(message)
        identity(source.get("root_identity"))
        if not isinstance(source.get("path"), str) or not source["path"]:
            message = "Provider injected-source path is missing"
            raise ProviderError(message)
    elif source.get("kind") == "image":
        if identity(source.get("identity")) != mapped:
            message = "Provider image-source identity differs"
            raise ProviderError(message)
    else:
        message = "Provider source classification is unavailable"
        raise ProviderError(message)
    return mapped, source.get("kind") == "injected"


def _render_device(item: object) -> tuple[int, int]:
    """Validate actor FD dev_t against retained host GPU and kernel operands."""
    device = record(item)
    major = integer(device.get("major"), minimum=1)
    minor = integer(device.get("minor"))
    sysfs = record(device.get("sysfs"))
    descriptors = rows(device.get("fds"))
    if not descriptors or any(type(fd) is not int or fd < 0 for fd in descriptors):
        message = "Provider actor render descriptor is missing"
        raise ProviderError(message)
    if (
        sysfs.get("major") != major
        or sysfs.get("minor") != minor
        or sysfs.get("subsystem") != "drm"
    ):
        message = "Provider actor/sysfs device number differs"
        raise ProviderError(message)
    if not all(
        isinstance(sysfs.get(key), str) and sysfs[key]
        for key in ("pci_slot", "vendor", "device", "driver", "device_path")
    ):
        message = "Provider GPU/kernel-driver identity is incomplete"
        raise ProviderError(message)
    kernel = record(device.get("kernel"))
    if not isinstance(kernel.get("release"), str) or not kernel["release"]:
        message = "Provider kernel observation is unavailable"
        raise ProviderError(message)
    if sysfs["driver"] == "nvidia" and (
        not isinstance(kernel.get("driver_version"), str)
        or not kernel["driver_version"]
        or (not isinstance(kernel.get("firmware"), str))
        or (not kernel["firmware"])
    ):
        message = "Provider NVIDIA kernel/firmware observation is unavailable"
        raise ProviderError(message)
    return major, minor


def validate_sample(value: object, receipt: Mapping[str, object]) -> dict[str, object]:
    """Require complete backing/source and actual actor DRM device observations."""
    sample = record(value)
    if sample.get("actor") != receipt.get("actor") or sample.get("live") is not True:
        message = "Provider sample lost the original live actor"
        raise ProviderError(message)
    if clock(sample.get("clock")) != clock(receipt.get("clock")):
        message = "Provider samples use incompatible clock domains"
        raise ProviderError(message)
    start = integer(sample.get("started_ns"), minimum=1)
    end = integer(sample.get("ended_ns"), minimum=1)
    if start < integer(receipt.get("observed_ns"), minimum=1) or end < start:
        message = "Provider sample has invalid acquisition clocks"
        raise ProviderError(message)
    objects = rows(sample.get("objects"))
    devices = rows(sample.get("devices"))
    if not objects or not devices:
        message = "Provider mapped objects or actor render FDs are missing"
        raise ProviderError(message)
    injected = False
    seen: set[tuple[int, int]] = set()
    for item in objects:
        mapped, is_injected = _mapped_object(item)
        if mapped in seen:
            message = "Provider mapped object is duplicated"
            raise ProviderError(message)
        seen.add(mapped)
        injected = injected or is_injected
    if not injected:
        message = "No mapped object joins the selected injected source"
        raise ProviderError(message)
    seen_devices: set[tuple[int, int]] = set()
    for item in devices:
        device = _render_device(item)
        if device in seen_devices:
            message = "Provider render device is duplicated"
            raise ProviderError(message)
        seen_devices.add(device)
    return sample


def _selected_sources(
    *,
    proof: Mapping[str, object],
    before: Mapping[str, object],
    after: Mapping[str, object],
) -> None:
    """Bind both samples to the selected host render device and source roots."""
    selected_device = rows(proof.get("selected_device"))
    if len(selected_device) != _IDENTITY_FIELDS:
        message = "Provider selected host device is unavailable"
        raise ProviderError(message)
    selected_pair = (
        integer(selected_device[0], minimum=1),
        integer(selected_device[1]),
    )
    source_roots = [record(item) for item in rows(proof.get("source_roots"))]
    if not source_roots:
        message = "Provider selected host source is unavailable"
        raise ProviderError(message)
    for sample in (before, after):
        devices = [record(item) for item in rows(sample["devices"])]
        if not any(
            (device["major"], device["minor"]) == selected_pair for device in devices
        ):
            message = "Provider actor opened another host render device"
            raise ProviderError(message)
        for item in rows(sample["objects"]):
            source = record(record(item)["source"])
            if source["kind"] != "injected":
                continue
            matching = [
                root
                for root in source_roots
                if root.get("identity") == source.get("root_identity")
                and isinstance(root.get("source"), str)
                and isinstance(source.get("path"), str)
                and PurePosixPath(str(source["path"])).is_relative_to(
                    str(root["source"])
                )
            ]
            if len(matching) != 1:
                message = "Provider mapped object belongs to another injected source"
                raise ProviderError(message)


def validate_provider_evidence(value: object, report: Mapping[str, object]) -> None:
    """Admit retained brackets against the same final renderer/input/exit report.

    Raises:
        ProviderError: For incomplete acquisition, changed actors, invalid domains,
            missing backing/source/device joins or absent ordinary completion.
    """
    proof = record(value)
    receipt = validate_actor_receipt(proof.get("receipt"))
    if (
        proof.get("schema") != PROVIDER_CONTRACT_VERSION
        or proof.get("status") != "complete"
    ):
        message = "Required DuckStation provider acquisition did not complete"
        raise ProviderError(message)
    before = validate_sample(proof.get("before"), receipt)
    after = validate_sample(proof.get("after"), receipt)
    _selected_sources(proof=proof, before=before, after=after)
    boundary = record(proof.get("boundary"))
    file_identity = identity(proof.get("boundary_identity"))
    if (
        before.get("publication_before") is not None
        or before.get("publication_after") is not None
        or identity(after.get("publication_before")) != file_identity
        or identity(after.get("publication_after")) != file_identity
        or integer(before["ended_ns"]) > integer(after["started_ns"])
        or boundary.get("boundary") != "before-chord"
        or boundary.get("status") != "incomplete"
        or clock(boundary.get("clock")) != clock(receipt["clock"])
    ):
        message = "Complete passive before/after publication bracket is missing"
        raise ProviderError(message)
    actor = record(receipt["actor"])
    pinned = {"pid": actor["pid"], "start": actor["start"]}
    boundary_actor = record(boundary.get("emulator"))
    boundary_launcher = record(boundary.get("launcher"))
    launcher = record(receipt["launcher"])
    transition = record(report.get("transition"))
    renderer = record(report.get("renderer"))
    if (
        boundary_actor != {**pinned, "live": True}
        or boundary_launcher.get("pid") != launcher["pid"]
        or boundary_launcher.get("start") != launcher["start"]
        or boundary_launcher.get("code") is not None
        or report.get("case") != boundary.get("case")
        or transition.get("emulator") != pinned
        or transition.get("native_guide_start") is not True
        or transition.get("same_emulator_exited") is not True
        or transition.get("launcher_code") != 0
        or transition.get("forced_teardown") is not False
        or renderer.get("pid") != actor["pid"]
        or renderer.get("start") != actor["start"]
        or renderer.get("selected") != receipt["renderer"]
        or renderer.get("active")
        not in (
            ("OpenGL", "OpenGLES") if receipt["renderer"] == "OpenGL" else ("Vulkan",)
        )
    ):
        message = "Provider bracket differs from the final game lifecycle"
        raise ProviderError(message)
    media = record(report.get("media"))
    if media.get("identity") != receipt["media_identity"]:
        message = "Provider bracket differs from selected media"
        raise ProviderError(message)
    # Endpoint equality is deliberately not a transient-exclusion guarantee.
    if proof.get("limits") != [
        "non-atomic",
        "loaded-objects-not-exclusive-execution",
        "transients-not-excluded",
    ]:
        message = "Provider evidence omits its attribution limits"
        raise ProviderError(message)
