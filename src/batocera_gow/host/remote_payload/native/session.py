"""Native session admission, lease lifetime and guarded stop/removal."""

import json
import os
import stat
import time
from contextlib import suppress
from pathlib import Path

from batocera_gow.common.files import identity, open_directory, write_at
from batocera_gow.common.records import NativeError, number, record, sequence, text
from batocera_gow.host.native.validation.audio_contracts import AudioObservationError
from batocera_gow.host.native.validation.pulse_discovery import require_service_health
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.observations import (
    process as observation_process,
)
from batocera_gow.host.remote_payload.native.observations import (
    snapshot as observation_snapshot,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
    retention_target_identity,
    validate_shared_root,
)
from batocera_gow.runtime.integration_cases import get_case, native_session_command
from batocera_gow.runtime.selection import ImageSelection

DEVICE_TABLE_COLUMNS = 2
INPUT_DEVICE_MAJOR = 13


def preflight(context: TargetContext) -> dict[str, object]:
    """Inspect installed roots and exact already-local packaged image."""
    wolf_values = sequence(json.loads(context.docker("inspect", text(context.wolf))))
    if len(wolf_values) != 1:
        msg = "Expected one Wolf container"
        raise NativeError(msg)
    wolf = record(wolf_values[0])
    environment = sequence(record(wolf.get("Config")).get("Env"))
    env = dict(text(v).split("=", 1) for v in environment if "=" in text(v))
    host_root = Path(text(context.request.get("host_root")))
    local_root = text(context.request.get("local_root"))
    # HOST_APPS_STATE_FOLDER is Wolf's local/container root. Wolf derives
    # the Docker-host root through its own container mount introspection.
    if env.get("HOST_APPS_STATE_FOLDER", "/etc/wolf") != local_root:
        msg = "Configured Wolf local state root disagrees with request"
        raise NativeError(msg)
    if context.request.get("content_roots") is not None:
        content_roots = record(context.request.get("content_roots"))
        for key in ("roms", "bios"):
            if not Path(text(content_roots.get(key))).resolve(strict=True).is_dir():
                msg = "Authorized content source is not a directory"
                raise NativeError(msg)
    render_node = Path(text(context.request.get("render_node")))
    if not stat.S_ISCHR(render_node.stat().st_mode):
        msg = "Selected native render node is not available"
        raise NativeError(msg)
    mounts = [record(v) for v in sequence(wolf.get("Mounts"))]
    local_stat = [
        int(v)
        for v in context.docker(
            "exec", text(wolf.get("Id")), "stat", "-Lc", "%d %i", local_root
        ).split()
    ]
    root_pin = validate_shared_root(
        root=host_root,
        local_root=local_root,
        mounts=mounts,
        local_identity=local_stat,
        protected=[text(v) for v in sequence(context.request.get("protected"))],
    )
    wolf_image = record(
        sequence(
            json.loads(context.docker("image", "inspect", text(wolf.get("Image"))))
        )[0]
    )
    wolf_revision = record(record(wolf_image.get("Config")).get("Labels") or {}).get(
        "org.opencontainers.image.revision"
    )
    if (
        # pragma: allowlist nextline secret
        wolf_revision != "2438f657400a304fd4d3ac485399d568a99d9975"
        or record(wolf.get("State")).get("Running") is not True
    ):
        msg = "Installed Wolf lifecycle/API revision is not qualified"
        raise NativeError(msg)
    profiles = [record(v) for v in sequence(context.api("profiles").get("profiles"))]
    if len([p for p in profiles if p.get("id") == context.request.get("profile")]) != 1:
        msg = "Expected existing profile is unavailable"
        raise NativeError(msg)
    image = (
        {"Id": None}
        if context.request.get("prepare_image") is True
        else context.verified_image()
    )
    local_runtime, host_runtime, driver_mount = context.runtime_mounts(env, mounts)
    device_rules = _native_device_rules()
    return {
        "wolf_id": text(wolf.get("Id")),
        "wolf_revision": wolf_revision,
        "root_pin": root_pin,
        "retention_target_identity": retention_target_identity(),
        "runtime_local": str(local_runtime),
        "runtime_host": str(host_runtime),
        "driver_mount": driver_mount,
        "device_rules": device_rules,
        "stop_container_on_exit": env.get("WOLF_STOP_CONTAINER_ON_EXIT") == "TRUE",
        "image": image.get("Id"),
        "source": context.request.get("source"),
        "build_id": context.request.get("build_id"),
        "snapshot": observation_snapshot.snapshot(context),
        "automatic_pull_race": (
            "Exact local image exists now; concurrent external removal can "
            "still trigger stock Wolf's automatic pull fallback."
        ),
    }


def _native_device_rules() -> list[str]:
    """Read effective kernel character-device majors required by native input."""
    majors: dict[str, int] = {}
    for line in Path("/proc/devices").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) == DEVICE_TABLE_COLUMNS and fields[0].isdecimal():
            majors[fields[1]] = int(fields[0])
    if majors.get("input") != INPUT_DEVICE_MAJOR or "hidraw" not in majors:
        msg = "Native input/hidraw cgroup capabilities are incomplete"
        raise NativeError(msg)
    return ["c 13:* rwm", "c " + str(majors["hidraw"]) + ":* rwm"]


def create_lobby(context: TargetContext, state: OwnedState) -> dict[str, object]:
    """Create exactly the lobby whose payload names this disposable state."""
    payload = record(context.request.get("payload"))
    development = context.development_bindings()
    runner = record(payload.get("runner"))
    requested = [text(value) for value in sequence(runner.get("mounts"))]
    expected = [
        mount["source"] + ":" + mount["destination"] + ":ro" for mount in development
    ]
    actual = [value for value in requested if ":/opt/gow-full-x86" in value]
    if sorted(actual) != sorted(expected):
        message = "Session development mounts differ from uploaded snapshot"
        raise NativeError(message)
    if (
        payload.get("runner_state_folder") != "test-runs/" + state.run_id
        or payload.get("name") != state.run_id
        or payload.get("profile_id") != context.request.get("profile")
    ):
        msg = "Create request does not match owned state"
        raise NativeError(msg)
    return context.api("lobbies/create", payload)


def inspect_container(context: TargetContext) -> dict[str, object]:
    """Inspect the owned container and canonicalize actual bind sources."""
    container = context.owned_container()
    roots_value = context.request.get("content_roots")
    canonical_roots: dict[str, object] | None = None
    if roots_value is not None:
        roots = record(roots_value)
        canonical_roots = {}
        for key in ("roms", "bios"):
            canonical = Path(text(roots.get(key))).resolve(strict=True)
            if not canonical.is_dir():
                msg = "Authorized content source is not a directory"
                raise NativeError(msg)
            canonical_roots[key] = str(canonical)
    observed_mounts = [record(v) for v in sequence(container.get("Mounts"))]
    for mount in observed_mounts:
        if mount.get("Type") == "bind":
            mount["Source"] = str(Path(text(mount.get("Source"))).resolve(strict=True))
    container["Mounts"] = observed_mounts
    return {"container": container, "content_roots": canonical_roots}


def inspect_integrity(context: TargetContext) -> dict[str, object]:
    """Invoke the checked installed read-only integrity inspector."""
    context.owned_container()
    return observation_process.docker_inspect_runtime(context)


def _lease_completed(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> bool:
    """Check the owned actor and an emulator's final publication, not its proof."""
    container = context.owned_container(completed_lease=True)
    if not container:
        return True
    identifier = context.request.get("canonical_id")
    if identifier is None:
        return False
    definition = get_case(text(identifier))
    if definition.adapter != "session" or definition.probe != "emulator":
        return False
    if (
        context.request.get("startup_resolved") is not True
        or not definition.applicable(ImageSelection.from_record(context.request))
        or not state.run_id.endswith("-" + definition.legacy_name)
        or record(container.get("Config")).get("Cmd")
        != native_session_command(definition.id)
    ):
        message = "Emulator lease does not match the owned case"
        raise NativeError(message)
    running = record(container.get("State")).get("Running")
    if type(running) is not bool:
        message = "Incomplete Docker activity for emulator lease"
        raise NativeError(message)
    if not running:
        return True
    evidence = open_directory(state.path / ".native-evidence")
    try:
        if identity(os.fstat(evidence)) != pin.get("evidence"):
            message = "Evidence directory changed before emulator lease"
            raise NativeError(message)
        # The producer links this final name only after writing the
        # complete report. Even an unsafe entry stops grants; collection
        # still has to admit its metadata, bytes and scenario assertions.
        try:
            os.stat(path="emulator-probe.json", dir_fd=evidence, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return True
    finally:
        os.close(evidence)


def update_lease(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Publish or revoke only the pinned owned control lease."""
    action = text(context.request.get("action"))
    completed = action == "lease" and _lease_completed(
        context=context, state=state, pin=pin
    )
    control = open_directory(state.path / ".native-control")
    try:
        if identity(os.fstat(control)) != pin.get("control"):
            msg = "Control directory changed before lease update"
            raise NativeError(msg)
        if action == "revoke" or completed:
            with suppress(FileNotFoundError):
                os.unlink("lease", dir_fd=control)
        else:
            data = json.dumps(
                {
                    "expires": time.monotonic()
                    + number(context.request.get("lease_seconds"))
                }
            ).encode()
            write_at(directory=control, name="lease-next", data=data, mode=0o644)
            os.replace(
                src="lease-next", dst="lease", src_dir_fd=control, dst_dir_fd=control
            )
    finally:
        os.close(control)
    if completed:
        # A terminal observation revokes the old grant but is not proof
        # of success. The host still needs the final report and cleanup.
        return {"confirmed": False, "completed": True}
    return {"confirmed": True}


def require_revoked_lease(state: OwnedState, pin: dict[str, object]) -> None:
    """Recheck the original home/control capability and require no input grant."""
    home = state.checked(pin)
    os.close(home)
    control = open_directory(state.path / ".native-control")
    try:
        if identity(os.fstat(control)) != pin.get("control"):
            msg = "Control directory changed before lobby completion"
            raise NativeError(msg)
        try:
            os.stat(path="lease", dir_fd=control, follow_symlinks=False)
        except FileNotFoundError:
            return
        msg = "Input lease remains before lobby completion"
        raise NativeError(msg)
    finally:
        os.close(control)


def require_unused_state(
    context: TargetContext, state: OwnedState, snapshot: dict[str, object]
) -> None:
    """Keep resource absence identical for cleanup and concurrent completion."""
    for container_value in sequence(snapshot.get("containers")):
        container = record(container_value)
        if container.get("owner") == context.request.get("token") or any(
            Path(text(source)).is_relative_to(state.path)
            for source in sequence(container.get("home"))
        ):
            msg = "Container may still use disposable state"
            raise NativeError(msg)
    for lobby_value in sequence(snapshot.get("lobbies")):
        lobby = record(lobby_value)
        if lobby.get("name") == context.request.get("case_id") or lobby.get(
            "runner"
        ) == context.request.get("runner"):
            msg = "Lobby may still use disposable state"
            raise NativeError(msg)


def _confirm_lobby_disappearance(
    context: TargetContext,
    state: OwnedState,
    pin: dict[str, object],
    initial: dict[str, object],
) -> dict[str, object]:
    """Withdraw no authority: independently prove absence after the exact error."""
    if context.request.get("startup_resolved") is not True:
        msg = "Unresolved startup forbids lobby completion"
        raise NativeError(msg)
    fresh = observation_snapshot.snapshot(context)
    try:
        before = require_service_health(initial.get("health"))
        after = require_service_health(fresh.get("health"))
    except AudioObservationError as error:
        message = "Independent service health changed during lobby completion"
        raise NativeError(message) from error
    if any(after.get(key) != before[key] for key in ("wolf_id", "wolf_started")):
        msg = "Independent service health changed during lobby completion"
        raise NativeError(msg)
    require_unused_state(context=context, state=state, snapshot=fresh)
    if any(
        record(row).get("id") == context.request.get("lobby_id")
        for row in sequence(fresh.get("lobbies"))
    ):
        msg = "Original lobby remains after its missing-ID response"
        raise NativeError(msg)
    if context.exact_container_present(text(context.request.get("container_id"))):
        msg = "Original container remains after lobby completion"
        raise NativeError(msg)
    require_revoked_lease(state, pin)
    return {"already_absent": True}


def stop_lobby(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Stop only the exact observed lobby identity."""
    wanted = text(context.request.get("lobby_id"))
    initial = observation_snapshot.snapshot(context)
    matches = [
        v for v in sequence(initial.get("lobbies")) if record(v).get("id") == wanted
    ]
    if not matches:
        return {"already_absent": True}
    if (
        len(matches) != 1
        or record(matches[0]).get("runner") != context.request.get("runner")
        or record(matches[0]).get("name") != context.request.get("case_id")
        or record(matches[0]).get("profile") != context.request.get("profile")
    ):
        msg = "Lobby identity changed before stop"
        raise NativeError(msg)
    result = context.api(
        "lobbies/stop",
        {"lobby_id": wanted, "pin": context.request.get("lobby_pin")},
    )
    if result.get("success") is True:
        return result
    return _confirm_lobby_disappearance(
        context=context, state=state, pin=pin, initial=initial
    )


def stop_container(context: TargetContext) -> dict[str, object]:
    """Stop the exact owned container and resolve concurrent absence."""
    if not context.owned_container(allow_absent=True):
        return {"already_absent": True}
    try:
        context.docker("stop", "--time", "3", text(context.request.get("container_id")))
    except NativeError:
        if context.exact_container_present(text(context.request.get("container_id"))):
            raise
        return {"already_absent": True}
    return {"confirmed": True}


def remove_container(context: TargetContext) -> dict[str, object]:
    """Remove only a proven stopped owned container."""
    container = context.owned_container(allow_absent=True)
    if not container:
        return {"already_absent": True}
    status = record(container.get("State"))
    if status.get("Running") is not False or status.get("Paused") is not False:
        msg = "Refusing to remove a running or unknown container"
        raise NativeError(msg)
    try:
        context.docker("rm", text(context.request.get("container_id")))
    except NativeError:
        if context.exact_container_present(text(context.request.get("container_id"))):
            raise
        return {"already_absent": True}
    return {"confirmed": True}


def remove_state(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Remove pinned state only after independent process/lobby absence proof."""
    if context.request.get("startup_resolved") is not True:
        msg = "Unresolved startup forbids state removal"
        raise NativeError(msg)
    snapshot = observation_snapshot.snapshot(context)
    require_unused_state(context=context, state=state, snapshot=snapshot)
    state.remove(pin)
    return {"removed": True}
