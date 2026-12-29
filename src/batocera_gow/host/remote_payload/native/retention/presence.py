"""Original-resource presence inspection without removal authority."""

import os
import stat
from pathlib import Path

from batocera_gow.common.files import identity, open_directory
from batocera_gow.common.records import (
    NativeError,
    record,
    sequence,
    text,
)
from batocera_gow.host.qualification.process import (
    process_start_ticks,
)
from batocera_gow.host.remote_payload.native.observations.contracts import (
    ObservationContext,
)
from batocera_gow.host.remote_payload.native.retention.bindings import (
    MAX_RETENTION_ID_CHARS,
)
from batocera_gow.host.remote_payload.native.state import (
    OwnedState,
)

_PRIVATE_DIRECTORY_MODE = 0o700


MAX_RETENTION_LOBBIES = 4096


_MAX_RETENTION_LOBBY_NAME_CHARS = 256


class PresenceObservation:
    """Borrow the original target while rechecking structural state presence."""

    def __init__(self, context: ObservationContext) -> None:
        """Keep scope decisions and all removal authority with the caller."""
        self.context = context

    def state_presence(
        self,
        state: OwnedState,
        pins: dict[str, object],
        protected: list[str],
        *,
        state_only: bool,
        settled_staging: bool,
    ) -> bool:
        """Recheck original directories, distinguishing structural state from users."""
        local = self.context.request["target_kind"] == "local"
        present = False
        for path, name in (
            (state.root, "root"),
            (state.path.parent, "parent"),
            (state.path, "home"),
        ):
            try:
                descriptor = open_directory(path)
            except FileNotFoundError:
                if name == "root" and not local:
                    message = "Original shared retention root is unavailable"
                    raise NativeError(message) from None
                continue
            try:
                if name != "home" and identity(os.fstat(descriptor)) != pins[name]:
                    message = "Original retention directory binding changed"
                    raise NativeError(message)
                if name == "home":
                    present = True
                    if (
                        settled_staging
                        and identity(os.fstat(descriptor)) != pins["home"]
                    ):
                        message = "Original settled home identity changed"
                        raise NativeError(message)
                if not settled_staging and (
                    name == "home" or (name == "root" and local and not state_only)
                ):
                    protected.append("original " + name + " remains present")
            finally:
                os.close(descriptor)
        return present


def retention_snapshot_presence(
    snapshot_pin: list[int] | None,
    snapshot_path: Path | None,
    protected: list[str],
    *,
    settled_staging: bool,
) -> bool:
    """Recheck the original frozen snapshot without deriving replacement pins."""
    present = False
    if snapshot_pin is not None and snapshot_path is not None:
        try:
            descriptor = open_directory(snapshot_path)
        except FileNotFoundError:
            pass
        else:
            try:
                if identity(os.fstat(descriptor)) != snapshot_pin:
                    message = "Original development snapshot binding changed"
                    raise NativeError(message)
                present = True
                if not settled_staging:
                    protected.append("original development snapshot remains present")
            finally:
                os.close(descriptor)
    return present


def retention_parent_presence(
    parent_roots: list[dict[str, object]], protected: list[str]
) -> None:
    """Recheck original parent roots and actual matching creator lifetimes."""
    for parent_pin in parent_roots:
        parent_root = Path(text(parent_pin["root"]))
        try:
            descriptor = open_directory(parent_root)
        except FileNotFoundError:
            pass
        else:
            try:
                observed = os.fstat(descriptor)
                if (observed.st_dev, observed.st_ino, observed.st_uid) != (
                    parent_pin["device"],
                    parent_pin["inode"],
                    parent_pin["uid"],
                ) or stat.S_IMODE(observed.st_mode) != _PRIVATE_DIRECTORY_MODE:
                    message = "Original parent root binding changed"
                    raise NativeError(message)
                protected.append("original parent root remains present")
            finally:
                os.close(descriptor)
        boot = (
            Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8").strip()
        )
        creator = parent_pin["creator_pid"]
        if type(creator) is not int:
            message = "Original parent creator identity is unavailable"
            raise NativeError(message)
        if (
            boot == parent_pin["boot_id"]
            and process_start_ticks(creator) == parent_pin["creator_start"]
        ):
            protected.append("original parent creator remains active")


def retention_lobbies(
    context: ObservationContext,
    state: OwnedState,
    resources: dict[str, object],
    protected: list[str],
) -> None:
    """Observe bounded lobby identities without stopping or adopting actors."""
    context.socket = text(context.request.get("api_socket"))
    lobbies = sequence(context.api("lobbies").get("lobbies"))
    if len(lobbies) > MAX_RETENTION_LOBBIES:
        message = "Retention lobby inventory exceeds bound"
        raise NativeError(message)
    for value in lobbies:
        lobby = record(value)
        identifier, name = text(lobby.get("id")), text(lobby.get("name"))
        runner = record(lobby.get("runner"))
        if (
            len(identifier) > MAX_RETENTION_ID_CHARS
            or len(name) > _MAX_RETENTION_LOBBY_NAME_CHARS
        ):
            message = "Retention lobby identity exceeds bound"
            raise NativeError(message)
        if (
            identifier in sequence(resources["lobbies"])
            or name == state.run_id
            or (
                context.request.get("runner") is not None
                and runner == context.request["runner"]
            )
        ):
            protected.append("original lobby remains present")


def retention_container_presence(
    context: ObservationContext,
    state: OwnedState,
    resources: dict[str, object],
    containers: list[dict[str, object]],
    protected: list[str],
) -> None:
    """Protect every original, labeled or expected container in any state."""
    expected = context.request.get("expected_container")
    for container in containers:
        identifier = text(container.get("Id"))
        labels = record(record(container.get("Config")).get("Labels") or {})
        name = text(container.get("Name"))
        if (
            identifier in sequence(resources["containers"])
            or labels.get("io.gow.integration.owner") == state.token
            or labels.get("io.gow.integration.run") == state.run_id
            or name == "/gow-system-" + state.run_id
            or (
                expected is not None
                and name == "/" + text(record(expected).get("name"))
            )
        ):
            protected.append("original container remains present")
