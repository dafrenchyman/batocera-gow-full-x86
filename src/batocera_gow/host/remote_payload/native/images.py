"""Read-only image availability, resource snapshots and pinned allocation."""

import os

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.images import image_identity
from batocera_gow.common.records import NativeError, record, sequence, text
from batocera_gow.host.remote_payload.native.context import TargetContext
from batocera_gow.host.remote_payload.native.state import OwnedState


def image_snapshot(context: TargetContext) -> dict[str, object]:
    """Inspect all Docker bind consumers without requiring a Wolf service."""
    containers: list[object] = []
    for container in context.inspect_all():
        mounts = [record(v) for v in sequence(container.get("Mounts"))]
        containers.append(
            {
                "id": text(container.get("Id")),
                "owner": record(
                    record(container.get("Config")).get("Labels") or {}
                ).get("io.gow.integration.owner"),
                "home": [m.get("Source") for m in mounts if m.get("Type") == "bind"],
            }
        )
    return {"containers": containers, "lobbies": []}


def image_status(context: TargetContext) -> dict[str, object]:
    """Inspect immutable remote image availability without loading or pulling."""
    wanted = text(context.request.get("image"))
    available = context.docker("image", "ls", "--quiet", "--no-trunc").split()
    if wanted not in available:
        return {"present": False}
    image = context.verified_image()
    expected = context.request.get("image_identity")
    if expected is not None and image_identity(image) != record(expected):
        message = "Resident native image configuration or ordered layers mismatch"
        raise NativeError(message)
    return {
        "present": True,
        "image": image.get("Id"),
        "identity": image_identity(image) if expected is not None else None,
    }


def allocate(context: TargetContext, state: OwnedState) -> dict[str, object]:
    """Allocate only beneath the previously pinned authorized shared root."""
    descriptor = open_directory(state.root)
    try:
        if identity(os.fstat(descriptor)) != context.request.get("root_pin"):
            msg = "Shared root identity changed before allocation"
            raise NativeError(msg)
    finally:
        os.close(descriptor)
    return {"pin": state.allocate()}
