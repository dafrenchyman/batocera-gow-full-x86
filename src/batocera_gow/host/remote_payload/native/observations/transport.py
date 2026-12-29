"""Bounded native transport observation."""

import base64
import json
import os
from contextlib import ExitStack

from batocera_gow.common.files import identity, open_directory, read_at
from batocera_gow.common.records import (
    NativeError,
    record,
)
from batocera_gow.host.remote_payload.native.observations import (
    failures as observation_failures,
)
from batocera_gow.host.remote_payload.native.observations import (
    startup as observation_startup,
)
from batocera_gow.host.remote_payload.native.observations import (
    terminal as observation_terminal,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
)


def _transport_observation(
    context: ObservationContext, state: OwnedState, pin: dict[str, object]
) -> dict[str, object]:
    """Read exact root-private proof without extending the app's lifetime."""
    if (
        context.request.get("transport_diagnostic") is not True
        or context.request.get("display_backend")
        not in ("stock-labwc", "xwayland-openbox")
        or not state.run_id.endswith("-receivers")
    ):
        msg = "Transport proof is not an owned native receiver"
        raise NativeError(msg)
    binding = record(context.request.get("transport_binding"))
    expected = context.diagnostic_request(state, pin, record(binding.get("init")))
    if binding != expected:
        msg = "Transport proof differs from its independently seeded owner"
        raise NativeError(msg)
    with ExitStack() as handles:
        home = state.checked(pin)
        handles.callback(os.close, home)
        control = open_directory(state.path / ".native-control")
        handles.callback(os.close, control)
        info = os.fstat(control)
        if (
            identity(info) != pin.get("control")
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_mode & 0o022
        ):
            msg = "Transport proof control directory identity changed"
            raise NativeError(msg)
        seeded = read_at(control, "transport-request.json", 16384, owner=(0, 0))
        if record(json.loads(seeded)) != binding:
            msg = "Transport proof seed changed before collection"
            raise NativeError(msg)
        data = read_at(control, "transport-result.json", 65536, owner=(0, 0))
        try:
            receipt: object = json.loads(data)
        except ValueError:
            # Retain bounded root bytes even when their JSON is malformed.
            receipt = None
        if identity(os.fstat(control)) != identity(info) or identity(
            os.stat(".native-control", dir_fd=home, follow_symlinks=False)
        ) != identity(info):
            msg = "Transport proof control directory changed during collection"
            raise NativeError(msg)
        return {
            "binding": binding,
            "receipt": receipt,
            "bytes_base64": base64.b64encode(data).decode("ascii"),
            "observation": {
                "source": "root-owned-durable-control",
                "control": identity(info),
                "current_compositor": "unobserved",
                "live_fd_inspection": "phase-time root facts, not fresh host facts",
            },
        }


def collect_transport_evidence(
    context: ObservationContext,
    state: OwnedState,
    pin: dict[str, object],
    files: dict[str, object],
    result: dict[str, object],
) -> None:
    """Keep the root-plane refusal separate from retained application files."""
    if (
        context.request.get("transport_diagnostic") is True
        and context.request.get("transport_full") is True
        and (
            "transport-probe.json" in files
            or (
                context.request.get("display_backend") == "xwayland-openbox"
                and context.request.get("transport_binding") is not None
            )
        )
    ):
        try:
            observed = _transport_observation(context=context, state=state, pin=pin)
            result["transport_root"] = observed
            if (
                context.request.get("display_backend") == "xwayland-openbox"
                and record(observed.get("receipt")).get("status") == "terminal-fault"
            ):
                observed["terminal_lifecycle"] = observation_startup.observe_startup(
                    context
                )
                observation_terminal.legacy_terminal_kernel(
                    state=state, pin=pin, observed=observed
                )
        except FileNotFoundError as error:
            if "transport-probe.json" in files:
                result["transport_inspection_failure"] = (
                    observation_failures.private_error(
                        operation="inspect-transport-root",
                        error=error,
                        operands={"case_id": state.run_id},
                    )
                )
        except (NativeError, OSError, ValueError) as error:
            # Application files survive independently of failed root collection.
            result["transport_inspection_failure"] = observation_failures.private_error(
                operation="inspect-transport-root",
                error=error,
                operands={"case_id": state.run_id},
            )
