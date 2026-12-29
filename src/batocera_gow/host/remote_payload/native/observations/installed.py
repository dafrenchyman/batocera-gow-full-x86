"""Bounded native installed observation."""

import json

from batocera_gow.common.records import (
    record,
    text,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.observations.failures import (
    InspectionError,
)


def inspect_installed(
    context: ObservationContext, binding: dict[str, object]
) -> dict[str, object]:
    """Execute the checked reader with its bounded native binding, if selected."""
    argv = [
        "docker",
        "exec",
        "-i",
        text(context.request.get("container_id")),
        "/usr/bin/python3",
        "-B",
        "/opt/gow-full-x86/native_checks.py",
        "inspect",
    ]
    data = context.command(
        argv,
        json.dumps(
            {
                "inventory": context.request.get("inventory"),
                "uid": context.request.get("uid"),
                "gid": context.request.get("gid"),
                **binding,
            }
        ),
    )
    response = record(json.loads(data))
    if response.get("ok") is not True:
        raise InspectionError(record(response.get("inspection_failure")))
    return record(response.get("result"))
