"""Bounded native process observation."""

import json
import os
import select
from contextlib import ExitStack

from batocera_gow.common.files import identity, open_directory, read_at
from batocera_gow.common.records import (
    NativeError,
    record,
)
from batocera_gow.host.remote_payload.native.observations import (
    installed as observation_installed,
)
from batocera_gow.host.remote_payload.native.observations import (
    legacy_process as observation_legacy_process,
)
from batocera_gow.host.remote_payload.native.observations import (
    process_identity as observation_process_identity,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)


def docker_inspect_runtime(context: ObservationContext) -> dict[str, object]:
    """Bind native inspection to the actual owned init, not a PID1 assumption."""
    if (
        context.request.get("display_backend") == "xwayland-openbox"
        and context.request.get("transport_diagnostic") is True
    ):
        return observation_legacy_process.legacy_required_hotkeys(context)
    if context.request.get("display_backend") != "stock-labwc":
        return observation_installed.inspect_installed(
            context,
            {
                "transport_diagnostic": context.request.get("transport_diagnostic")
                is True
            },
        )
    with ExitStack() as handles:
        container = context.owned_container()
        pid = record(container.get("State")).get("Pid")
        if type(pid) is not int or pid <= 1:
            msg = "Native owned container init binding failed"
            raise NativeError(msg)
        descriptor = os.pidfd_open(pid)
        handles.callback(os.close, descriptor)
        expected = observation_process_identity.native_init_snapshot(context, container)
        if select.select([descriptor], [], [], 0)[0]:
            msg = "Native owned container init changed"
            raise NativeError(msg)
        try:
            binding: dict[str, object] = {"native_init": expected}
            keyboard = _diagnostic_binding(
                context=context, native_init=expected, kind="keyboard"
            )
            if keyboard is not None:
                binding["keyboard_source"] = keyboard
            return observation_installed.inspect_installed(context, binding)
        finally:
            current = context.owned_container()
            if (
                record(current.get("State")).get("Pid") != pid
                or select.select([descriptor], [], [], 0)[0]
                or observation_process_identity.native_init_snapshot(context, current)
                != expected
            ):
                msg = "Native owned container init changed"
                raise NativeError(msg)


def _diagnostic_binding(
    context: ObservationContext, native_init: dict[str, int], *, kind: str
) -> dict[str, object] | None:
    """Recover only the exact host-seeded diagnostic request, never app JSON."""
    if kind not in ("keyboard", "transport"):
        msg = "Unknown native diagnostic binding"
        raise NativeError(msg)
    if context.request.get(kind + "_diagnostic") is not True:
        return None
    state = context.state()
    pin = record(context.request.get("pin"))
    home = state.checked(pin)
    os.close(home)
    control = open_directory(state.path / ".native-control")
    try:
        info = os.fstat(control)
        if (
            identity(info) != pin.get("control")
            or info.st_uid != 0
            or info.st_mode & 0o022
        ):
            msg = "Native diagnostic control is not pinned root state"
            raise NativeError(msg)
        try:
            data = read_at(control, kind + "-request.json", 16384)
        except FileNotFoundError:
            return None
        expected = context.diagnostic_request(state, pin, native_init)
        if record(json.loads(data)) != expected:
            msg = "Native diagnostic request binding changed"
            raise NativeError(msg)
        return expected
    finally:
        os.close(control)
