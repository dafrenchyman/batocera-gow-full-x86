"""Install and execute the additive stock-dispatched lifecycle hook.

The script is deliberately copied into stock's recursive scripts directory. A
symlink or an executable mode alone would not prove stock can directly exec it.
Conflicting files are retained, and startup refuses to claim hook admission.
"""

import json
import os
import socket
import stat
import struct
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.runtime.emulators.overrides import (
    DIRECTORY_FLAGS,
    publish_absent_config,
)

HOOK_NAME = "gow-stock-game"
HOOK_PATH = Path("/userdata/system/scripts") / HOOK_NAME
ROOT = Path("/run/gow-full-x86-native")
REQUEST_TIMEOUT = 5.0
MAX_PACKET = 65536
HOOK_MODE = 0o755
HOOK_ARGUMENTS = 5
LAUNCHER_PREFIX_ARGUMENTS = 2


def _require_executable_mount(path: Path) -> None:
    """Reject noexec userdata without executing the installed hook."""
    if os.statvfs(path).f_flag & os.ST_NOEXEC:
        message = "Stock hook userdata mount is noexec"
        raise PermissionError(message)


def install_hook(*, home: Path, uid: int, gid: int, asset: Path) -> dict[str, object]:  # noqa: C901, PLR0912 - retain pinned-directory publication and every user-conflict preservation refusal in one owned transaction.
    """Install absent trusted bytes, preserving all existing modified user files.

    Returns the install/preservation disposition and expected inode/content.
    Checks executable prerequisites without launching a diagnostic.
    Explicit ``admit_hook`` checks actual execution as the application user.
    """
    expected = asset.read_bytes()
    if not expected.startswith(b"#!/usr/bin/python3\n"):
        message = "Stock hook requires the absolute stock Python shebang"
        raise ValueError(message)
    if not home.is_absolute() or ".." in home.parts or home == Path("/"):
        message = "Unsafe stock hook home"
        raise ValueError(message)
    with ExitStack() as resources:
        current = os.open("/", DIRECTORY_FLAGS)
        resources.callback(os.close, current)
        for home_component in home.parts[1:]:
            current = os.open(home_component, DIRECTORY_FLAGS, dir_fd=current)
            resources.callback(os.close, current)
        for component in (None, "userdata", "system", "scripts"):
            if component is not None:
                try:
                    os.mkdir(component, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
                else:
                    child = os.open(component, DIRECTORY_FLAGS, dir_fd=current)
                    resources.callback(os.close, child)
                    info = os.fstat(child)
                    if info.st_uid != os.geteuid() or os.listdir(child):  # noqa: PTH208 - inspect the pinned directory FD, never a substituted path.
                        message = "Stock hook directory was substituted"
                        raise RuntimeError(message)
                    os.fchown(child, uid, gid)
                    os.fchmod(child, 0o755)
                current = os.open(component, DIRECTORY_FLAGS, dir_fd=current)
                resources.callback(os.close, current)
            info = os.fstat(current)
            if (info.st_uid, info.st_gid) != (uid, gid):
                message = "Unsafe stock hook directory ownership"
                raise RuntimeError(message)
        try:
            descriptor = os.open(
                HOOK_NAME,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                dir_fd=current,
            )
        except FileNotFoundError:
            disposition = publish_absent_config(
                current=current,
                expected=expected,
                uid=uid,
                gid=gid,
                override_name=HOOK_NAME,
                mode=0o755,
            )
            if disposition != "installed":
                return {"disposition": disposition, "effective_executable": False}
            descriptor = os.open(
                HOOK_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=current
            )
        except OSError:
            return {
                "disposition": "preserved-modified-destination",
                "effective_executable": False,
            }
        else:
            disposition = "already-installed"
        resources.callback(os.close, descriptor)
        info = os.fstat(descriptor)
        content = os.read(descriptor, len(expected) + 1)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or (info.st_uid, info.st_gid) != (uid, gid)
            or content != expected
        ):
            return {
                "disposition": "preserved-modified-destination",
                "effective_executable": False,
            }
        if stat.S_IMODE(info.st_mode) != HOOK_MODE:
            return {
                "disposition": "preserved-nonexecutable-destination",
                "effective_executable": False,
            }
        _require_executable_mount(home / "userdata/system/scripts" / HOOK_NAME)
        return {
            "disposition": disposition,
            "content": expected.decode("utf-8"),
            "inode": [info.st_dev, info.st_ino],
            "path": str(home / "userdata/system/scripts" / HOOK_NAME),
            "effective_executable": True,
        }


def hook_identity(path: Path) -> dict[str, object]:
    """Pin bounded script bytes without following a replaced user path."""
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    try:
        before = os.fstat(descriptor)
        content = os.read(descriptor, MAX_PACKET + 1)
        after = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or len(content) > MAX_PACKET
            or (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_size)
            != (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_size)
        ):
            msg = "Stock hook script identity changed"
            raise PermissionError(msg)
        return {
            "inode": [before.st_dev, before.st_ino],
            "content": content.decode("utf-8"),
            "mode": stat.S_IMODE(before.st_mode),
        }
    finally:
        os.close(descriptor)


def admit_hook(
    *, installed: Mapping[str, object], command: Sequence[str], env: Mapping[str, str]
) -> dict[str, object]:
    """Directly exec the installed shebang as the app on its actual mounted path.

    The fixed admission argument performs no callback or device operation.
    EACCES from noexec and interpreter/shebang errors refuse startup. The stock
    dispatcher's later actual invocation is independently bound by the service.
    """
    if installed.get("disposition") not in ("installed", "already-installed"):
        message = "Stock hook conflict prevents effective execution admission"
        raise RuntimeError(message)
    path = Path(str(installed["path"]))
    before = path.stat(follow_symlinks=False)
    identity = hook_identity(path)
    if (
        identity["inode"] != installed.get("inode")
        or identity["content"] != installed.get("content")
        or identity["mode"] != HOOK_MODE
    ):
        msg = "Stock hook changed before effective execution admission"
        raise PermissionError(msg)
    _require_executable_mount(path)
    result = subprocess.run(  # noqa: S603 - fixed admitted script and trusted drop-privilege argv, never a shell.
        [*command, str(path), "--admission"],
        env=env,
        capture_output=True,
        timeout=REQUEST_TIMEOUT,
        check=True,
    )
    after = path.stat(follow_symlinks=False)
    if hook_identity(path) != identity:
        msg = "Stock hook changed during effective execution admission"
        raise PermissionError(msg)
    if (
        result.stdout != b"gow-stock-game-hook-admitted\n"
        or result.stderr
        or (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_mode)
        != (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_mode)
    ):
        message = "Stock hook execution admission changed or returned invalid evidence"
        raise RuntimeError(message)
    return {
        **installed,
        "effective_executable": True,
        "mount_noexec": False,
        "shebang": "/usr/bin/python3",
        "direct_execution": True,
    }


def validate_launch_arguments(arguments: Sequence[str], argv: Sequence[str]) -> None:
    """Refuse malformed stock argv or disagreement with the actual launcher.

    Stock may infer emulator/core, so absent switches are not fabricated values.
    Actual emulator selection is separately pinned before any stop request.
    """
    if (
        len(arguments) != HOOK_ARGUMENTS
        or arguments[0] not in ("gameStart", "gameStop")
        or any(not value or "\0" in value for value in arguments)
    ):
        message = "Invalid stock lifecycle arguments"
        raise ValueError(message)
    if len(argv) < LAUNCHER_PREFIX_ARGUMENTS or argv[1] != "/usr/bin/batocera-launch":
        message = "Lifecycle caller parent is not the stock launcher"
        raise ValueError(message)
    for flag, expected, required in (
        ("-system", arguments[1], True),
        ("-emulator", arguments[2], False),
        ("-core", arguments[3], False),
        ("-rom", arguments[4], True),
    ):
        positions = [index for index, value in enumerate(argv) if value == flag]
        if (
            (required and not positions)
            or len(positions) > 1
            or (
                positions
                and (
                    positions[0] + 1 >= len(argv) or argv[positions[0] + 1] != expected
                )
            )
        ):
            message = "Stock lifecycle arguments disagree with the owned launch"
            raise ValueError(message)


def main() -> None:
    """Submit exactly stock's five arguments over the bounded root-owned endpoint."""
    arguments = sys.argv[1:]
    if len(arguments) != HOOK_ARGUMENTS or arguments[0] not in (
        "gameStart",
        "gameStop",
    ):
        message = "Stock hook expects event, system, emulator, core and rom"
        raise ValueError(message)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as connection:
        connection.settimeout(REQUEST_TIMEOUT)
        connection.connect(str(ROOT / "shortcut-control"))
        pid, uid, _gid = struct.unpack(
            "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if (pid, uid) != (1, 0):
            message = "Stock hook endpoint is not the owned root session"
            raise PermissionError(message)
        connection.sendall(
            json.dumps({"command": "stock-event", "arguments": arguments}).encode()
        )
        payload, ancillary, flags, _address = connection.recvmsg(
            MAX_PACKET, socket.CMSG_SPACE(4)
        )
        if ancillary or flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
            message = "Invalid stock hook response"
            raise RuntimeError(message)
        response: object = json.loads(payload)
        if not isinstance(response, dict) or response.get("ok") is not True:
            message = "Stock lifecycle request refused"
            raise RuntimeError(message)


if __name__ == "__main__":
    main()
