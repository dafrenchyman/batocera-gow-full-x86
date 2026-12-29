"""Original-resource bindings inspection without removal authority."""

import os
import re
import stat
from pathlib import Path

from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.remote_payload.native.namespace import LocalNamespace
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.observations.startup import (
    MAX_PROCESS_ID,
    MAX_USER_ID,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
    retention_target_identity,
)

_RETENTION_PIN_FIELDS = 5


_MAX_RETENTION_RESOURCES = 64


MAX_RETENTION_ID_CHARS = 128


MAX_DEVELOPMENT_MOUNTS = 128


_SNAPSHOT_LAYOUT_PARENTS = 3


_MAX_PARENT_CASES = 12


_MAX_RETENTION_PATH_CHARS = 4096


_MAX_RETENTION_TARGET_CHARS = 255


def retention_pin(value: object, kind: int) -> list[int]:
    """Require a complete bounded original allocation identity, never a new stat."""
    if (
        not isinstance(value, list)
        or len(value) != _RETENTION_PIN_FIELDS
        or any(type(part) is not int or not 0 <= part < 2**64 for part in value)
        or value[1] == 0
        or value[2] != kind
        or value[3] > MAX_USER_ID
        or value[4] > MAX_USER_ID
    ):
        message = "Incomplete original retention allocation pin"
        raise NativeError(message)
    return value


def _retention_snapshot_path(
    context: ObservationContext,
    state: OwnedState,
    snapshot: object,
    mounts: list[object],
) -> Path:
    """Admit a frozen original upload's ownership and exact mount layout."""
    saved = record(context.request.get("retention_snapshot"))
    if set(saved) != {"snapshot", "pin"} or saved["snapshot"] != snapshot:
        message = "Original development snapshot pin is unavailable"
        raise NativeError(message)
    snapshot_pin = retention_pin(saved["pin"], stat.S_IFDIR)
    if snapshot_pin[3] != os.geteuid():
        message = "Original development snapshot ownership differs"
        raise NativeError(message)
    runtime: Path | None = None
    for value in mounts:
        mount = record(value)
        source = Path(text(mount.get("source")))
        destination = Path(text(mount.get("destination")))
        expected_runtime = source.parent
        if len(expected_runtime.parents) < _SNAPSHOT_LAYOUT_PARENTS:
            message = "Original development snapshot layout differs"
            raise NativeError(message)
        home = expected_runtime.parents[2]
        if (
            set(mount) != {"source", "destination", "mode"}
            or mount["mode"] != "ro"
            or not source.is_absolute()
            or ".." in source.parts
            or home.parent != state.root / "test-runs"
            or re.fullmatch(r"[a-z0-9][a-z0-9-]{15,95}", home.name) is None
            or expected_runtime
            != home / ".native-control" / ("development-" + text(snapshot)) / "runtime"
            or destination != Path("/opt/gow-full-x86") / source.name
            or (runtime is not None and runtime != expected_runtime)
        ):
            message = "Original development snapshot layout differs"
            raise NativeError(message)
        runtime = expected_runtime
    if runtime is None:
        message = "Original development snapshot is missing"
        raise NativeError(message)
    return runtime.parent


def _retention_resource_ids(resources: dict[str, object]) -> None:
    """Admit complete bounded original container and lobby identifiers."""
    for name in ("containers", "lobbies"):
        values = sequence(resources.get(name))
        if (
            len(values) > _MAX_RETENTION_RESOURCES
            or any(
                not isinstance(value, str)
                or len(value) > MAX_RETENTION_ID_CHARS
                or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]*", value) is None
                for value in values
            )
            or len(set(values)) != len(values)
        ):
            message = "Invalid original retention resource identities"
            raise NativeError(message)
        if name == "containers" and any(
            re.fullmatch(r"[a-f0-9]{64}", text(value)) is None for value in values
        ):
            message = "Invalid original retention container identity"
            raise NativeError(message)


def retention_resources(
    context: ObservationContext, state: OwnedState
) -> tuple[dict[str, object], list[Path]]:
    """Admit bounded original resource IDs and derived frozen snapshot paths."""
    resources = record(context.request.get("retention_resources"))
    if set(resources) != {
        "containers",
        "lobbies",
        "development_snapshot",
        "shared_container",
    }:
        message = "Incomplete original retention resource identities"
        raise NativeError(message)
    _retention_resource_ids(resources)
    for field, collection in (
        ("container_id", "containers"),
        ("lobby_id", "lobbies"),
    ):
        if context.request.get(field) is not None and context.request[
            field
        ] not in sequence(resources[collection]):
            message = "Original observed resource identity was omitted"
            raise NativeError(message)
    shared = resources.get("shared_container")
    if shared is not None and re.fullmatch(r"[a-f0-9]{64}", text(shared)) is None:
        message = "Invalid original shared container identity"
        raise NativeError(message)
    snapshot = resources.get("development_snapshot")
    if snapshot != context.request.get("development_snapshot"):
        message = "Original development snapshot identity differs"
        raise NativeError(message)
    candidates = [state.path]
    mounts = sequence(context.request.get("development_mounts", []))
    if snapshot is None:
        if (
            mounts
            or context.request.get("execution_mode", "packaged") != "packaged"
            or context.request.get("retention_snapshot") is not None
        ):
            message = "Missing original development snapshot identity"
            raise NativeError(message)
        return resources, candidates
    if (
        re.fullmatch(r"[a-f0-9]{32}", text(snapshot)) is None
        or context.request.get("execution_mode") != "development"
        or not mounts
        or len(mounts) > MAX_DEVELOPMENT_MOUNTS
    ):
        message = "Invalid original development snapshot context"
        raise NativeError(message)
    candidates.append(
        _retention_snapshot_path(
            context=context,
            state=state,
            snapshot=snapshot,
            mounts=mounts,
        )
    )
    return resources, candidates


def retention_parent_roots(context: ObservationContext) -> list[dict[str, object]]:
    """Admit only original fixed parent-input producer capabilities."""
    roots = sequence(context.request.get("retention_parent_roots", []))
    if len(roots) > _MAX_RETENTION_RESOURCES:
        message = "Original parent root inventory exceeds bound"
        raise NativeError(message)
    admitted: dict[str, dict[str, object]] = {}
    fields = {
        "schema",
        "root",
        "device",
        "inode",
        "uid",
        "token",
        "owner",
        "image",
        "build_id",
        "required_cases",
        "creator_pid",
        "creator_start",
        "boot_id",
    }
    for value in roots:
        pin = record(value)
        root = text(pin.get("root"))
        if (
            set(pin) != fields
            or type(pin.get("schema")) is not int
            or pin["schema"] != 1
            or len(root) > MAX_RETENTION_ID_CHARS
            or re.fullmatch(r"/tmp/gp-[A-Za-z0-9_-]+", root) is None  # noqa: S108 - exact owned namespace validation; original pins remain required.
            or any(
                type(pin.get(key)) is not int
                for key in (
                    "device",
                    "inode",
                    "uid",
                    "creator_pid",
                    "required_cases",
                )
            )
            or pin["uid"] != os.geteuid()
            or pin["image"] != context.request.get("image")
            or pin["build_id"] != context.request.get("build_id")
            or re.fullmatch(r"[a-f0-9]{64}", text(pin.get("token"))) is None
            or re.fullmatch(r"[a-f0-9]{32}", text(pin.get("owner"))) is None
            or re.fullmatch(r"[1-9][0-9]{0,31}", text(pin.get("creator_start"))) is None
            or re.fullmatch(
                r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",
                text(pin.get("boot_id")),
            )
            is None
        ):
            message = "Original parent root capability differs"
            raise NativeError(message)
        retention_pin(
            [pin["device"], pin["inode"], stat.S_IFDIR, pin["uid"], 0], stat.S_IFDIR
        )
        creator, required = pin["creator_pid"], pin["required_cases"]
        if (
            type(creator) is not int
            or not 0 < creator <= MAX_PROCESS_ID
            or type(required) is not int
            or not 1 <= required <= _MAX_PARENT_CASES
        ):
            message = "Original parent root creator or case identity differs"
            raise NativeError(message)
        if root in admitted and admitted[root] != pin:
            message = "Original parent root identities conflict"
            raise NativeError(message)
        admitted[root] = pin
    return list(admitted.values())


def retention_original_pins(
    context: ObservationContext, state: OwnedState
) -> dict[str, object]:
    """Admit exact target, credentials and original allocation bindings."""
    if (
        context.request.get("run_id") != state.run_id
        or re.fullmatch(r"[a-f0-9]{64}", state.token) is None
        or state.uid > MAX_USER_ID
        or state.gid > MAX_USER_ID
        or len(str(state.root)) > _MAX_RETENTION_PATH_CHARS
        or str(state.root) != text(context.request.get("host_root"))
        or not state.root.is_absolute()
        or ".." in state.root.parts
        or state.root == Path("/")
        or context.request.get("target_kind") not in {"local", "ssh"}
        or len(text(context.request.get("target"))) > _MAX_RETENTION_TARGET_CHARS
        or re.fullmatch(r"sha256:[a-f0-9]{64}", text(context.request.get("image")))
        is None
        or re.fullmatch(r"[a-f0-9]{32}", text(context.request.get("build_id"))) is None
        or context.request.get("target_identity") != retention_target_identity()
    ):
        message = "Original retention target or allocation identity differs"
        raise NativeError(message)
    pins = record(context.request.get("pin"))
    if set(pins) != {"root", "parent", "home", "control", "evidence", "marker"}:
        message = "Incomplete original retention allocation pins"
        raise NativeError(message)
    for name in pins:
        pin = retention_pin(
            pins[name], stat.S_IFREG if name == "marker" else stat.S_IFDIR
        )
        if name in {"home", "evidence"} and pin[3:] != [state.uid, state.gid]:
            message = "Original retention allocation credentials differ"
            raise NativeError(message)
        if name in {"parent", "control", "marker"} and pin[3] != os.geteuid():
            message = "Original retention control ownership differs"
            raise NativeError(message)
        if name == "root" and pin[3] not in {0, os.geteuid()}:
            message = "Original retention root ownership differs"
            raise NativeError(message)
    if context.request.get("root_pin") != pins["root"]:
        message = "Original retention root binding differs"
        raise NativeError(message)
    return pins


def retention_expected_container(
    context: ObservationContext, state: OwnedState
) -> None:
    """Admit the original expected container after its resource identities."""
    expected = context.request.get("expected_container")
    if expected is not None:
        original = record(expected)
        fields = {
            "image",
            "token",
            "run_id",
            "uid",
            "gid",
            "host_root",
            "pin",
            "root_pin",
            "build_id",
            "target_kind",
            "target",
        }
        if (
            not fields.issubset(original)
            or original.get("name") != "gow-system-" + state.run_id
            or any(original[field] != context.request.get(field) for field in fields)
        ):
            message = "Original expected container bindings differ"
            raise NativeError(message)


def retention_inodes(
    context: ObservationContext,
    state: OwnedState,
    pins: dict[str, object],
    snapshot_path: Path | None,
    parent_roots: list[dict[str, object]],
) -> tuple[dict[tuple[int, int], Path], list[int] | None]:
    """Index original allocation/upload/parent identities for the kernel scan."""
    inodes = {
        (pin[0], pin[1]): state.path
        for name in ("home", "control", "evidence", "marker")
        for pin in [
            retention_pin(
                pins[name], stat.S_IFREG if name == "marker" else stat.S_IFDIR
            )
        ]
    }
    snapshot_pin: list[int] | None = None
    if snapshot_path is not None:
        snapshot_pin = retention_pin(
            record(context.request["retention_snapshot"])["pin"], stat.S_IFDIR
        )
        inodes[(snapshot_pin[0], snapshot_pin[1])] = snapshot_path
    for parent_pin in parent_roots:
        parent_root = Path(text(parent_pin["root"]))
        parent_identity = retention_pin(
            [
                parent_pin["device"],
                parent_pin["inode"],
                stat.S_IFDIR,
                parent_pin["uid"],
                0,
            ],
            stat.S_IFDIR,
        )
        inodes[(parent_identity[0], parent_identity[1])] = parent_root
    return inodes, snapshot_pin


def retention_namespace_inodes(
    namespace: LocalNamespace,
    pins: dict[str, object],
    candidates: list[Path],
    inodes: dict[tuple[int, int], Path],
) -> None:
    """Join the namespace's original marker and root to the allocation scan."""
    saved = namespace.saved_pin()
    if [
        saved["device"],
        saved["inode"],
        stat.S_IFDIR,
        saved["uid"],
        saved["gid"],
    ] != pins["root"]:
        message = "Original local namespace and allocation root differ"
        raise NativeError(message)
    candidates.append(namespace.root)
    root_pin = retention_pin(pins["root"], stat.S_IFDIR)
    inodes[(root_pin[0], root_pin[1])] = namespace.root
    marker_pin = retention_pin(saved["marker"], stat.S_IFREG)
    inodes[(marker_pin[0], marker_pin[1])] = namespace.root
