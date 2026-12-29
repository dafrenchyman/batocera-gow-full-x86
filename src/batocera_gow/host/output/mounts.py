"""Parse kernel mount views and translate only established filesystem aliases."""

import re
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.output.reference_matches import ReferenceMatches
from batocera_gow.host.output.visibility import ReferenceVisibilityError

_MOUNTINFO_MIN_FIELDS = 6
_MOUNTINFO_TAIL_FIELDS = 3
_OCTAL_ESCAPE = re.compile(r"\\([0-7]{3})")

type Mount = tuple[str, str, str, list[str]]


def decode_path(value: str) -> str:
    """Decode kernel mount-table octal escapes without resolving filesystem paths."""
    return _OCTAL_ESCAPE.sub(lambda match: chr(int(match[1], 8)), value)


def parse_mountinfo(text: str) -> list[Mount]:
    """Return device, backing root, mountpoint and options for each proc row."""
    rows: list[Mount] = []
    for line in text.splitlines():
        before, separator, after = line.partition(" - ")
        fields = before.split()
        tail = after.split()
        if (
            not separator
            or len(fields) < _MOUNTINFO_MIN_FIELDS
            or len(tail) != _MOUNTINFO_TAIL_FIELDS
        ):
            operation = "invalid mount visibility"
            raise ReferenceVisibilityError(operation)
        if (
            not fields[0].isdecimal()
            or not fields[1].isdecimal()
            or re.fullmatch(r"[0-9]+:[0-9]+", fields[2]) is None
            or not (
                fields[3].startswith("/")
                or (
                    tail[0] == "nsfs"
                    and re.fullmatch(
                        r"(?:net|mnt|uts|ipc|pid|user|cgroup|time):\[[0-9]+\]",
                        fields[3],
                    )
                    is not None
                )
            )
            or not fields[4].startswith("/")
        ):
            operation = "invalid mount visibility"
            raise ReferenceVisibilityError(operation)
        rows.append(
            (
                fields[2],
                decode_path(fields[3]),
                decode_path(fields[4]),
                [fields[5], *fields[6:], tail[2]],
            )
        )
    return rows


def check_proc_inventory(proc_root: Path, host_mounts: list[Mount]) -> None:
    # A foreign namespace can mount proc with hidepid without restricting our
    # own inventory. Only the mount supplying the selected proc root matters.
    """Refuse hidden process inventories on the selected proc filesystem."""
    resolved_proc = proc_root.resolve()
    covering = [
        mount for mount in host_mounts if resolved_proc.is_relative_to(mount[2])
    ]
    if not covering:
        return
    selected = max(covering, key=lambda mount: len(Path(mount[2]).parts))
    if any(
        option.startswith("hidepid=") and option not in {"hidepid=0", "hidepid=off"}
        for group in selected[3]
        for option in group.split(",")
    ):
        # UID zero inside a user namespace does not prove host PID visibility.
        operation = "restricted process inventory"
        raise ReferenceVisibilityError(operation, permission_denied=True)


def scan_mounts(
    matches: ReferenceMatches,
    text: str,
    pid: str,
    host_mounts: Mapping[str, list[Mount]],
) -> None:
    """Record output aliases exposed by one actor mount namespace."""
    reason = f"mount namespace {pid}"
    for device, root, mountpoint, options in parse_mountinfo(text):
        matches.add(mountpoint, reason, canonical=True)
        # Roots are filesystem-relative, not host paths. Private tmpfs mounts
        # can have "/tmp" roots unrelated to the host's /tmp. Translate only
        # through host mounts of the same filesystem before matching sources.
        for _, host_root, host_point, _ in host_mounts.get(device, []):
            if Path(root).is_relative_to(host_root):
                translated = Path(host_point) / Path(root).relative_to(host_root)
                # A same-path ancestor mount only exposes the ordinary host
                # tree, like "/home" mounted at "/home". Aliased sources need
                # broad matching; mounts at/inside output still match directly.
                matches.add(
                    str(translated),
                    reason,
                    broad=root != host_root and translated != Path(mountpoint),
                    canonical=True,
                )
        for group in options:
            for option in group.split(","):
                name, separator, value = option.partition("=")
                if separator and name in {"lowerdir", "upperdir", "workdir"}:
                    for entry in value.split(":"):
                        matches.add(decode_path(entry), reason)
