"""Owned diagnostic request and replay publication for one selected actor."""

import json
import os
import select
from contextlib import ExitStack

from batocera_gow.common.files import identity, open_directory, write_at
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.observations import (
    process_identity as observation_process_identity,
)
from batocera_gow.host.remote_payload.native.state import OwnedState
from batocera_gow.host.renderer_provider_remote import (
    observe_provider,
    provider_preflight,
)
from batocera_gow.runtime.diagnostics.emulators.renderer.contract import ProviderError
from batocera_gow.runtime.integration_cases import NATIVE_REPLAY_RECORD


def seed_keyboard(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Arm only the original exact owned frontend keyboard challenge."""
    return _seed_diagnostic(context=context, state=state, pin=pin, kind="keyboard")


def seed_transport(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Arm the exact owned native receiver's finite eight-case transaction."""
    return _seed_diagnostic(context=context, state=state, pin=pin, kind="transport")


def _seed_diagnostic(
    context: TargetContext, state: OwnedState, pin: dict[str, object], *, kind: str
) -> dict[str, object]:
    """Publish one fixed diagnostic request without creating a kernel device."""
    if kind not in ("keyboard", "transport"):
        msg = "Unknown native diagnostic binding"
        raise NativeError(msg)
    suffix = "-frontend" if kind == "keyboard" else "-receivers"
    prefix = "GOW_NATIVE_" + kind.upper()
    if (
        context.request.get(kind + "_diagnostic") is not True
        or context.request.get("display_backend")
        not in (
            ("stock-labwc", "xwayland-openbox")
            if kind == "transport"
            else ("stock-labwc",)
        )
        or not state.run_id.endswith(suffix)
        or os.geteuid() != 0
    ):
        msg = "Native diagnostic is not the exact owned selected case"
        raise NativeError(msg)
    with ExitStack() as resources:
        container = context.owned_container()
        pid = record(container.get("State")).get("Pid")
        if type(pid) is not int or pid <= 1:
            msg = "Native owned container init binding failed"
            raise NativeError(msg)
        handle = os.pidfd_open(pid)
        resources.callback(os.close, handle)
        native_init = observation_process_identity.native_init_snapshot(
            context, container
        )
        expected_env = {
            prefix: "key-menu-once" if kind == "keyboard" else "stock-eight",
            prefix + "_RUN": state.run_id,
            prefix + "_IMAGE": text(context.request.get("image")),
            prefix + "_BUILD_ID": text(context.request.get("build_id")),
            prefix + "_OWNER": state.token,
        }
        env = sequence(record(container.get("Config")).get("Env"))
        if any(
            [
                item
                for item in env
                if isinstance(item, str) and item.startswith(key + "=")
            ]
            != [key + "=" + value]
            for key, value in expected_env.items()
        ):
            msg = "Native diagnostic environment differs from its owner"
            raise NativeError(msg)
        checked = state.checked(pin)
        resources.callback(os.close, checked)
        control = open_directory(state.path / ".native-control")
        resources.callback(os.close, control)
        info = os.fstat(control)
        if (
            identity(info) != pin.get("control")
            or info.st_uid != 0
            or info.st_mode & 0o022
        ):
            msg = "Native diagnostic control is not pinned root state"
            raise NativeError(msg)
        binding = context.diagnostic_request(
            state=state, pin=pin, native_init=native_init
        )
        if select.select([handle], [], [], 0)[0]:
            msg = "Native owned container init changed"
            raise NativeError(msg)
        write_at(
            directory=control,
            name=kind + "-request.json",
            data=json.dumps(binding, sort_keys=True).encode(),
            mode=0o600,
        )
        current = context.owned_container()
        if (
            record(current.get("State")).get("Pid") != pid
            or select.select([handle], [], [], 0)[0]
            or observation_process_identity.native_init_snapshot(context, current)
            != native_init
        ):
            msg = "Native owned container init changed"
            raise NativeError(msg)
        return {"seeded": True, "binding": binding}


def seed_selection(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Seed one bounded private replay record for the exact selected case."""
    container = context.owned_container()
    environment = sequence(record(container.get("Config")).get("Env"))
    selected = [
        text(setting).removeprefix("GOW_EMULATOR_CASE=")
        for setting in environment
        if text(setting).startswith("GOW_EMULATOR_CASE=")
    ]
    system = text(context.request.get("system"))
    value = record(context.request.get("selection"))
    data = json.dumps(value, sort_keys=True).encode("utf-8")
    if (
        value.get("schema") != 1
        or len(selected) != 1
        or not selected[0].startswith(system + "-")
        or not state.run_id.endswith("-" + selected[0])
        or value.get("system") != system
        or len(data) > 1024 * 1024
    ):
        msg = "Invalid bounded selected-case reproduction record"
        raise NativeError(msg)
    home = state.checked(pin)
    with ExitStack() as pinned:
        pinned.callback(os.close, home)
        name = NATIVE_REPLAY_RECORD.parent.name
        os.mkdir(path=name, mode=0o700, dir_fd=home)
        replay = os.open(
            path=name, flags=os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=home
        )
        pinned.callback(os.close, replay)
        before = os.fstat(replay)
        if before.st_uid != os.geteuid() or before.st_mode & 0o077:
            msg = "Unsafe native replay directory before seeding"
            raise NativeError(msg)
        # Keep the directory inaccessible to the app until the file is complete.
        write_at(
            directory=replay,
            name=NATIVE_REPLAY_RECORD.name,
            data=data,
            owner=(state.uid, state.gid),
        )
        os.fchmod(replay, 0o700)
        os.fchown(fd=replay, uid=state.uid, gid=state.gid)
        if identity(os.stat(path=name, dir_fd=home, follow_symlinks=False)) != identity(
            os.fstat(replay)
        ):
            msg = "Native replay directory changed during seeding"
            raise NativeError(msg)
    return {"seeded": True}


def verify_qualified(context: TargetContext, state: OwnedState) -> dict[str, object]:
    """Recheck the qualified case through the checked installed reader."""
    container = context.owned_container()
    expected = record(context.request.get("expected"))
    case = text(expected.get("case"))
    environment = sequence(record(container.get("Config")).get("Env"))
    if (
        not state.run_id.endswith("-" + case)
        or "GOW_EMULATOR_CASE=" + case not in environment
        or expected.get("backend") not in ("libretro", "duckstation", "xemu")
    ):
        msg = "Qualified case does not match owned native session"
        raise NativeError(msg)
    actor = str(state.uid) + ":" + str(state.gid)
    prefix = [
        "docker",
        "exec",
        "-i",
        "--user",
        actor,
        text(context.request.get("container_id")),
        "/usr/bin/python3",
        "-B",
    ]
    response = record(
        json.loads(
            context.command(
                [*prefix, "/opt/gow-full-x86/native_checks.py", "qualified"],
                json.dumps(expected),
            )
        )
    )
    return {"matched": response.get("matched") is True}


def provider_preflight_operation(context: TargetContext) -> dict[str, object]:
    """Translate provider refusal without losing its original private cause."""
    try:
        return provider_preflight(context)
    except ProviderError as error:
        message = "Required renderer provider prerequisites failed"
        raise NativeError(message) from error


def provider_observe_operation(
    context: TargetContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Observe only an already checked owned allocation and exact game actor."""
    try:
        return observe_provider(operations=context, state=state, pin=pin)
    except ProviderError as error:
        message = "Required renderer provider observation failed"
        raise NativeError(message) from error
