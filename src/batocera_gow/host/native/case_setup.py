"""Construct selected native case requests and private replay inputs."""

import json
import uuid

from batocera_gow.common.records import NativeError
from batocera_gow.host.native.case import NativeCase
from batocera_gow.host.native.run_state import CoordinationState
from batocera_gow.runtime.emulators.media.catalog import EMULATOR_CASES, emulator_case
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.emulators.source_logs import SOURCE_LOG_BYTES, SOURCE_LOG_ROOT
from batocera_gow.runtime.integration_cases import (
    CaseDefinition,
    get_case,
    native_session_command,
)


def selection_for(
    coordinator: CoordinationState, identifier: str
) -> dict[str, object] | None:
    """Resolve a canonical recipe's request without collapsing shared backends."""
    definition = get_case(identifier)
    if definition.probe != "emulator":
        return None
    qualified = coordinator.config.qualified_inputs.get(definition.legacy_name)
    if qualified is not None:
        return qualified.selection
    if identifier in coordinator.replay_selections:
        return coordinator.replay_selections[identifier]
    if definition.legacy_name in ("psx-duckstation", "psx-duckstation-vulkan"):
        paired = next(
            (
                selection
                for case_id, selection in coordinator.replay_selections.items()
                if get_case(case_id).legacy_name
                in ("psx-duckstation", "psx-duckstation-vulkan")
            ),
            None,
        )
        if paired is not None:
            return paired
    return coordinator.config.selection


def validate_case_requirements(coordinator: CoordinationState, name: str) -> None:
    """Refuse unavailable selected-case dependencies before creating identities."""
    if name not in ("frontend", "receivers"):
        emulator_case(name)
    if coordinator.config.roots is None and name not in (
        "frontend",
        "receivers",
        "mrboom-mrboom",
    ):
        msg = "External media roots are required for the selected emulator"
        raise MediaError(msg)


def configure_case_options(
    coordinator: CoordinationState,
    options: dict[str, object],
    definition: CaseDefinition,
) -> None:
    """Declare bounded source logs and the fixed installed dispatcher command."""
    c = coordinator.config
    if definition.source_log_directories:
        host = options["HostConfig"]
        if not isinstance(host, dict):
            message = "Invalid case host configuration"
            raise NativeError(message)
        host["Tmpfs"] = {
            str(SOURCE_LOG_ROOT): (
                f"rw,noexec,nosuid,nodev,size={SOURCE_LOG_BYTES},"
                f"uid={c.uid},gid={c.gid},mode=0700"
            ),
        }
    options["Cmd"] = native_session_command(definition.id)


def make_case(coordinator: CoordinationState, name: str) -> NativeCase:
    """Use independent homes and collision-resistant capability identities."""
    if not coordinator.config.session_required:
        message = "Image-only admission cannot create a session case"
        raise NativeError(message)
    validate_case_requirements(coordinator=coordinator, name=name)
    c = coordinator.config
    case_id = (
        coordinator.run_id + "-" + str(len(coordinator.cases) + 1).zfill(3) + "-" + name
    )
    token = uuid.uuid4().hex + uuid.uuid4().hex
    env = [
        "LANG=en_US.UTF-8",
        "LC_ALL=en_US.UTF-8",
        "GOW_DEBUG=" + c.debug,
        "GOW_INTEGRATION_MODE=" + c.execution_mode,
        "GOW_NATIVE_RESULTS=/home/retro/.native-evidence",
        "GOW_NATIVE_LEASE=/home/retro/.native-control/lease",
        "GOW_NATIVE_FRONTEND_TIMEOUT=" + str(c.budgets.scenario),
    ]
    if c.development_snapshot is not None:
        env.append("GOW_DEVELOPMENT_SNAPSHOT=" + c.development_snapshot)
    if (
        name == "frontend"
        and c.image_selection.display_backend == "stock-labwc"
        and c.frontend_scope == "full"
    ):
        env.extend(
            key + "=" + value
            for key, value in (
                ("GOW_NATIVE_KEYBOARD", "key-menu-once"),
                ("GOW_NATIVE_KEYBOARD_RUN", case_id),
                ("GOW_NATIVE_KEYBOARD_IMAGE", c.image),
                ("GOW_NATIVE_KEYBOARD_BUILD_ID", c.build_id),
                ("GOW_NATIVE_KEYBOARD_OWNER", token),
            )
        )
    options: dict[str, object] = {
        "Labels": {"io.gow.integration.owner": token},
        "HostConfig": {
            "IpcMode": "private",
            "Privileged": False,
            "ShmSize": 2 * 1024**3,
            "NetworkMode": "bridge",
            "CapAdd": ["NET_ADMIN", "SYS_NICE", "SYS_PTRACE"],
        },
    }
    definition = coordinator.active_definition
    if definition is None:
        message = "Resolved integration recipe required before allocation"
        raise NativeError(message)
    configure_case_options(
        coordinator=coordinator, options=options, definition=definition
    )
    if name == "receivers":
        # Scenario selection is owned by the installed shared dispatcher.
        env.extend(
            [
                "GOW_INPUT_TRIAL_RESULTS=/home/retro/.native-evidence",
                "GOW_INPUT_TRIAL_GATE=/home/retro/.native-control/lease",
            ]
        )
        env.extend(
            key + "=" + value
            for key, value in (
                ("GOW_NATIVE_TRANSPORT", "stock-eight"),
                ("GOW_NATIVE_TRANSPORT_RUN", case_id),
                ("GOW_NATIVE_TRANSPORT_IMAGE", c.image),
                ("GOW_NATIVE_TRANSPORT_BUILD_ID", c.build_id),
                ("GOW_NATIVE_TRANSPORT_OWNER", token),
            )
        )
        if c.receiver_case is not None:
            env.append("GOW_INPUT_TRIAL_CASE=" + c.receiver_case)
    if any(case.identifier == name for case in EMULATOR_CASES):
        env.append("GOW_EMULATOR_NEGATIVE_CONTROL=" + c.negative_control)
        env.append("GOW_EMULATOR_CASE=" + name)
        if name == "mrboom-mrboom":
            env.append("GOW_MRBOOM_DISPLAY=" + c.mrboom_display)
        if selection_for(coordinator=coordinator, identifier=definition.id) is not None:
            env.append("GOW_EMULATOR_REPRODUCE=1")
    runner: dict[str, object] = {
        "type": "docker",
        "name": "GowNative" + coordinator.run_id,
        "image": c.image,
        "mounts": (
            c.roots.wolf_mounts()
            if c.roots is not None and name != "mrboom-mrboom"
            else []
        )
        + [
            mount["source"] + ":" + mount["destination"] + ":ro"
            for mount in c.development_mounts
        ],
        "devices": ["/dev/uinput:/dev/uinput:rwm"],
        "env": env,
        "ports": [],
        "base_create_json": json.dumps(options, separators=(",", ":")),
    }
    payload: dict[str, object] = {
        "profile_id": c.profile,
        "name": case_id,
        "pin": [int(v) for v in str(int(uuid.uuid4().hex[:8], 16)).zfill(10)],
        "multi_user": False,
        "stop_when_everyone_leaves": False,
        "runner_state_folder": "test-runs/" + case_id,
        "runner": runner,
        "video_settings": {
            "width": c.requested_mode.width,
            "height": c.requested_mode.height,
            "refresh_rate": c.requested_mode.refresh,
            "wayland_render_node": c.render_node,
            "runner_render_node": c.render_node,
            "video_producer_buffer_caps": c.video_caps,
        },
        "audio_settings": {"channel_count": 2},
        "client_settings": {"run_uid": c.uid, "run_gid": c.gid},
    }
    return NativeCase(
        name=name,
        case_id=case_id,
        token=token,
        payload=payload,
        runner=runner,
        canonical_id=definition.id,
    )
