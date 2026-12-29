"""Effect-free input evidence validation shared by live and retained readers."""

import re

from batocera_gow.common.records import NativeError, record, sequence
from batocera_gow.host.native.validation.contracts import ValidationSettings

DEVICE_ID_FIELDS = 2

INODE_ID_FIELDS = 3

SECCOMP_FILTER = 2


def proc_ids_match(value: object, expected: int) -> bool:
    """Accept exactly four proc UID/GID IDs separated by ASCII spaces or tabs."""
    return (
        isinstance(value, str)
        and re.fullmatch(r"[ \t]*[0-9]+(?:[ \t]+[0-9]+){3}[ \t]*", value) is not None
        and all(int(identifier) == expected for identifier in value.split())
    )


def validate_credentials(
    integrity: dict[str, object], *, settings: ValidationSettings
) -> list[dict[str, object]]:
    """Require inspected inventory and capability-free app credentials."""
    credentials = [record(v) for v in sequence(integrity.get("credentials"))]
    uinput = sequence(integrity.get("uinput"))
    userdata = record(integrity.get("userdata"))
    if (
        userdata.get("link") != "/home/retro/userdata"
        or len(sequence(userdata.get("identity"))) != INODE_ID_FIELDS
    ):
        msg = "Native userdata binding is not established"
        raise NativeError(msg)
    if (
        integrity.get("inventory") != settings.inventory
        or integrity.get("supervisor_pid") != 1
        or integrity.get("effective_seccomp") != SECCOMP_FILTER
        or len(uinput) != DEVICE_ID_FIELDS
        or any(type(v) is not int or v < 0 for v in uinput)
    ):
        msg = "Incomplete packaged integrity/input observations"
        raise NativeError(msg)
    if not credentials or any(
        not proc_ids_match(v.get("Uid"), settings.uid)
        or not proc_ids_match(v.get("Gid"), settings.gid)
        or any(
            v.get(key) != "0000000000000000"
            for key in ("CapInh", "CapPrm", "CapEff", "CapAmb")
        )
        or v.get("NoNewPrivs") != "1"
        for v in credentials
    ):
        msg = "Incomplete capability-free app identity observations"
        raise NativeError(msg)
    return credentials


def validate_actor_lineage(actors: list[dict[str, object]]) -> None:
    """Prove all approved input actors descend from one pinned application root."""
    by_pid = {actor["pid"]: actor for actor in actors}
    roots = {actor["application_root_pid"] for actor in actors}
    if len(by_pid) != len(actors) or len(roots) != 1:
        msg = "Incomplete approved native uinput actor observations"
        raise NativeError(msg)
    root = next(iter(roots))
    if root not in by_pid or by_pid[root]["parent_pid"] != 1:
        msg = "Incomplete approved native uinput actor observations"
        raise NativeError(msg)
    for actor in actors:
        ancestor = actor["pid"]
        visited: set[object] = set()
        while ancestor != root:
            if ancestor in visited or ancestor not in by_pid:
                msg = "Incomplete approved native uinput actor observations"
                raise NativeError(msg)
            visited.add(ancestor)
            ancestor = by_pid[ancestor]["parent_pid"]


def validate_native_uinput(
    integrity: dict[str, object],
    credentials: list[dict[str, object]],
    *,
    settings: ValidationSettings,
) -> None:
    """Require one retained stock creator and no raw input authority."""
    status = record(integrity.get("native_input"))
    sources = sequence(status.get("sources"))
    actors = [record(v) for v in sequence(integrity.get("uinput_actors"))]
    approved = sequence(integrity.get("approved_process_ids"))
    if (
        integrity.get("display_backend") != "stock-labwc"
        or status.get("display_backend") != "stock-labwc"
        or status.get("ready") is not True
        or status.get("worker_connected") is not False
        or status.get("app_uid") != settings.uid
        or status.get("app_gid") != settings.gid
        or status.get("route") != "stock-final-keyboard-to-LabWC-libinput"
        or any(
            status.get(key) != "native-parent-seat-to-LabWC-wayland"
            for key in ("parent_keyboard_route", "parent_pointer_route")
        )
        or len(sources) != 1
        or len(actors) != 1
        or not sequence(status.get("input_fds"))
        or approved != [item.get("pid") for item in credentials]
        or any(item.get("CapBnd") != "0000000000000000" for item in credentials)
    ):
        msg = (
            "Native final evdev, parent-seat routes "
            "or confined app observations missing"
        )
        raise NativeError(msg)
    final = record(sources[0])
    actor = actors[0]
    if (
        actor.get("pid") != final.get("source_pid")
        or actor.get("pid") not in approved
        or actor.get("retained_creator") is not True
        or actor.get("raw_node_authority") is not False
        or final.get("role") != "final"
        or final.get("name") != "batocera hotkeys"
        or status.get("compositor_pid") not in approved
    ):
        msg = "Native retained keyboard owner or display ancestry differs"
        raise NativeError(msg)


def validate_uinput_actors(
    integrity: dict[str, object],
    credentials: list[dict[str, object]],
    *,
    settings: ValidationSettings,
) -> None:
    """Apply the selected native-retention or legacy raw-authority contract."""
    if settings.image_selection.display_backend == "stock-labwc":
        validate_native_uinput(
            integrity=integrity, credentials=credentials, settings=settings
        )
        return
    approved = sequence(integrity.get("approved_process_ids"))
    actors = [record(v) for v in sequence(integrity.get("uinput_actors"))]
    if (
        not approved
        or any(type(pid) is not int or pid <= 1 for pid in approved)
        or len(set(approved)) != len(approved)
        or not actors
    ):
        msg = "Incomplete approved native uinput actor observations"
        raise NativeError(msg)
    for actor in actors:
        for key in (
            "pid",
            "parent_pid",
            "start_time_ticks",
            "application_root_pid",
        ):
            number = actor.get(key)
            minimum = 1 if key in ("pid", "application_root_pid") else 0
            if type(number) is not int or number <= minimum:
                msg = "Incomplete approved native uinput actor observations"
                raise NativeError(msg)
        if (
            actor.get("read_write") is not True
            or actor["pid"] not in approved
            or not any(c.get("pid") == actor["pid"] for c in credentials)
        ):
            msg = "Incomplete approved native uinput actor observations"
            raise NativeError(msg)
    validate_actor_lineage(actors)
