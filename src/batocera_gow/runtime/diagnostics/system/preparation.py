"""Fresh-home admission, bridge parsing and effective mount policy."""

import os
import re
import shlex
import stat
from pathlib import Path

from .contracts import PRIVATE_MODE


def bridge_environment(text: str) -> dict[str, str]:
    """Read Build.bridge's generated exports as data, never through a shell."""
    result: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            export, assignment = shlex.split(line, comments=True)
            if export != "export":
                message = "Expected one generated export assignment"
                raise ValueError(message)  # noqa: TRY301 - retain the original generated line.
            key, separator, value = assignment.partition("=")
            if (
                separator != "="
                or not value
                or key in result
                or re.fullmatch(r"GOW_[A-Z0-9_]+", key) is None
            ):
                message = "Invalid or duplicate generated bridge variable"
                raise ValueError(message)  # noqa: TRY301 - retain the original generated line.
        except ValueError as error:
            message = "Invalid installed bridge assignment"
            original = RuntimeError(message)
            original.add_note(f"bridge.env line {number}: {line}")
            raise original from error
        result[key] = value
    if "GOW_SETPRIV" not in result:
        message = "Installed bridge lacks GOW_SETPRIV"
        raise RuntimeError(message)
    return result


def mount_record(path: Path) -> dict[str, object]:
    """Read the effective mount's execution policy, including nested mounts."""
    resolved = path.resolve(strict=True)
    selected: tuple[int, list[str], list[str]] | None = None
    for line in Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        separator = fields.index("-")
        mount = Path(fields[4].replace("\\040", " ").replace("\\134", "\\"))
        if (resolved == mount or resolved.is_relative_to(mount)) and (
            selected is None or len(mount.parts) > selected[0]
        ):
            selected = (len(mount.parts), fields, fields[separator + 1 :])
    if selected is None:
        message = "Effective system fixture mount unavailable"
        raise RuntimeError(message)
    _, fields, filesystem = selected
    options = set(fields[5].split(",")) | set(filesystem[2].split(","))
    return {
        "path": str(path),
        "resolved": str(resolved),
        "mountpoint": fields[4],
        "filesystem": filesystem[0],
        "options": sorted(options),
        "executable": "noexec" not in options,
    }


def admit_fresh_home(home: Path) -> dict[str, object]:
    """Admit the maintained root-owned host controls, never existing userdata.

    Ownership tokens remain private to their original root-owned files. Fixture
    baselines must not copy/relabel those host controls into application state.
    """
    names = {path.name for path in home.iterdir()}
    if names - {".native-evidence", ".native-owner", ".native-control"}:
        message = "System adapter requires fresh disposable home"
        raise RuntimeError(message)
    if not names.intersection({".native-owner", ".native-control"}):
        return {"allocation": "private-container-layer"}
    if not {".native-owner", ".native-control"}.issubset(names):
        message = "Incomplete maintained system ownership controls"
        raise RuntimeError(message)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    root = os.open(home, flags | os.O_DIRECTORY)
    try:
        owner = os.open(".native-owner", flags, dir_fd=root)
        try:
            info = os.fstat(owner)
            token = os.read(owner, 65)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (info.st_uid, info.st_gid) != (0, 0)
                or stat.S_IMODE(info.st_mode) != PRIVATE_MODE
                or re.fullmatch(b"[a-f0-9]{64}", token) is None
            ):
                message = "Unsafe maintained system owner marker"
                raise RuntimeError(message)
        finally:
            os.close(owner)
        control = os.open(".native-control", flags | os.O_DIRECTORY, dir_fd=root)
        try:
            metadata = os.fstat(control)
            if (metadata.st_uid, metadata.st_gid) != (0, 0) or metadata.st_mode & 0o022:
                message = "Unsafe maintained system control directory"
                raise RuntimeError(message)
            return {
                "allocation": "maintained-owned-state",
                "control_uid": metadata.st_uid,
                "control_gid": metadata.st_gid,
                "control_mode": stat.S_IMODE(metadata.st_mode),
                "owner_uid": info.st_uid,
                "owner_gid": info.st_gid,
                "owner_mode": stat.S_IMODE(info.st_mode),
            }
        finally:
            os.close(control)
    finally:
        os.close(root)
