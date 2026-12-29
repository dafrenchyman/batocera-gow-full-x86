"""Read-only packaged inventory and complete runtime inspection."""

import contextlib
import json
import os
import stat
from pathlib import Path

from batocera_gow.runtime.diagnostics.input.inspection.credentials import (
    APP_IDENTITY_ERROR,
    application_credentials,
)
from batocera_gow.runtime.diagnostics.input.inspection.keyboard import (
    keyboard_binding,
    locked_keyboard_observation,
)
from batocera_gow.runtime.diagnostics.input.inspection.legacy import (
    legacy_transport_inspection,
)
from batocera_gow.runtime.diagnostics.input.inspection.native import (
    native_application_credentials,
)
from batocera_gow.runtime.diagnostics.input.inspection.publication import KEYBOARD_ERROR
from batocera_gow.runtime.diagnostics.input.inspection.shortcut import (
    SHORTCUT_STATE,
    shortcut_snapshot,
)
from batocera_gow.runtime.input.admission import (
    DiagnosticError,
    object_value,
    require_keyboard_observation,
)
from batocera_gow.runtime.input.inspection import (
    native_keyboard_inspection,
    stock_shortcut_inspection,
)
from batocera_gow.runtime.input.processes import proc_fields

_SECCOMP_FILTER = 2


def _inventory_presence(value: object) -> dict[str, object]:
    """Observe declared installed paths without hashing project or stock files."""
    inventory = object_value(value)
    observed: dict[str, object] = {}
    for name in inventory:
        if (
            name != "/lib/libudev.so.1.6.3"
            and not name.startswith(("/opt/gow-full-x86/", "/usr/", "/etc/hotkeygen/"))
        ) or ".." in name.split("/"):
            message = "Invalid inventory inspection path"
            raise DiagnosticError(message)
        path = Path(name)
        info = path.lstat()
        if not (
            stat.S_ISREG(info.st_mode)
            or stat.S_ISDIR(info.st_mode)
            or stat.S_ISLNK(info.st_mode)
        ):
            message = "Installed inventory path is not a file"
            raise DiagnosticError(message)
        link = ""
        if stat.S_ISLNK(info.st_mode):
            # Preserve the exact upstream spelling without following the link.
            link = os.readlink(path)  # noqa: PTH115
        observed[name] = {
            "type": stat.S_IFMT(info.st_mode),
            "mode": stat.S_IMODE(info.st_mode),
            "uid": info.st_uid,
            "gid": info.st_gid,
            "size": info.st_size if stat.S_ISREG(info.st_mode) else 0,
            "link": link,
        }
    return observed


def _package_permissions() -> None:
    """Inspect root, additive ancestors and every staged child without mutation."""
    for path in (
        Path("/"),
        Path("/opt"),
        Path("/opt/gow-full-x86"),
        *Path("/opt/gow-full-x86").rglob("*"),
    ):
        info = path.lstat()
        if (
            info.st_uid != 0
            or (not stat.S_ISLNK(info.st_mode) and info.st_mode & 0o022)
            or any(
                key in os.listxattr(path, follow_symlinks=False)
                for key in ("system.posix_acl_access", "system.posix_acl_default")
            )
        ):
            message = "Additive package is writable or has ACLs"
            raise DiagnosticError(message)


def inspect_runtime(request: dict[str, object]) -> dict[str, object]:
    """Read installed paths and app credentials without launching a probe.

    The request supplies installed inventory paths and the positive application UID/GID.
    Only allowlisted stock/additive paths are observed. Package ancestry, ACLs,
    confined userdata, supervisor status, seccomp and pinned live actors must
    all agree before numeric observations are returned. Nothing is written.
    Explicit keyboard_source inspection holds the shared root lock across this
    entire snapshot, including unchanged app credential and lifetime checks.

    Raises:
        DiagnosticError: If an integrity, containment or security check fails.
        OSError: If required runtime files or kernel observations are unavailable.
    """
    with stock_shortcut_inspection():
        if "keyboard_source" in request:
            with native_keyboard_inspection():
                return _inspect_runtime(request)
        return _inspect_runtime(request)


def _inspect_runtime(  # noqa: C901, PLR0915 - package, userdata, identity and source gates remain in their security-significant order.
    request: dict[str, object],
) -> dict[str, object]:
    observed = _inventory_presence(request.get("inventory"))
    _package_permissions()
    userdata = Path("/userdata")
    home_userdata = Path("/home/retro/userdata")
    # Match the raw stock target exactly. Path.readlink normalizes spelling and
    # would admit differently spelled targets that this containment gate rejects.
    if (
        not userdata.is_symlink()
        or os.readlink(userdata) != "/home/retro/userdata"  # noqa: PTH115
        or home_userdata.is_symlink()
        or not home_userdata.is_dir()
    ):
        message = "Userdata is not confined to the native disposable home"
        raise DiagnosticError(message)
    userdata_info = home_userdata.stat()
    status_path = Path("/run/gow-full-x86-input-transport.json")
    status_info = status_path.lstat()
    if (
        not stat.S_ISREG(status_info.st_mode)
        or status_info.st_uid != 0
        or status_info.st_mode & 0o022
    ):
        message = "Supervisor PID/app identity is not established"
        raise DiagnosticError(message)
    status = object_value(json.loads(status_path.read_text(encoding="utf-8")))
    uid, gid = request.get("uid"), request.get("gid")
    if type(uid) is not int or type(gid) is not int or uid <= 0 or gid <= 0:
        raise DiagnosticError(APP_IDENTITY_ERROR)
    if status.get("pid") != 1 or status.get("app_uid") != uid or status.get("error"):
        message = "Supervisor PID/app identity is not established"
        raise DiagnosticError(message)
    own_status = proc_fields(Path("/proc/self/status"))
    if own_status.get("Seccomp", "").strip() != str(_SECCOMP_FILTER):
        message = "Effective container seccomp filter missing"
        raise DiagnosticError(message)
    uinput = Path("/dev/uinput").stat()
    if not stat.S_ISCHR(uinput.st_mode):
        message = "Native uinput device missing"
        raise DiagnosticError(message)
    native = status.get("display_backend") == "stock-labwc"
    keyboard: dict[str, object] = {}

    def observe_creators() -> list[tuple[int, int]]:
        """Add source authority only after the unchanged app/init/lifetime gates."""
        require_keyboard_observation(condition=native)
        raw = locked_keyboard_observation(
            status=status,
            uinput=uinput,
            expected_init=request.get("native_init"),
            expected_binding=keyboard_binding(
                request["keyboard_source"], request.get("native_init")
            ),
        )
        keyboard["keyboard_source"] = raw
        entries = raw["creators"]
        if not isinstance(entries, list):
            raise DiagnosticError(KEYBOARD_ERROR)
        pairs: list[tuple[int, int]] = []
        for entry in entries:
            pair = object_value(entry)
            pid, number = pair.get("pid"), pair.get("fd")
            if type(pid) is not int or type(number) is not int:
                raise DiagnosticError(KEYBOARD_ERROR)
            pairs.append((pid, number))
        return pairs

    shortcut: dict[str, object] = {}
    if native:
        with contextlib.ExitStack() as handles:
            if os.path.lexists(Path(SHORTCUT_STATE)):
                shortcut = handles.enter_context(
                    shortcut_snapshot(
                        uid=uid,
                        gid=gid,
                        uinput=uinput,
                        expected_init=request.get("native_init"),
                    )
                )
            credentials, actors = native_application_credentials(
                status=status,
                uid=uid,
                gid=gid,
                uinput=uinput,
                expected_init=request.get("native_init"),
                shortcut=shortcut,
                observe_creators=(
                    observe_creators if "keyboard_source" in request else None
                ),
            )
    else:
        if "keyboard_source" in request:
            require_keyboard_observation(condition=False)
        credentials, actors = application_credentials(status, uid, gid, uinput)
    legacy_transport: dict[str, object] = {}
    if not native and request.get("transport_diagnostic") is True:
        legacy_transport = legacy_transport_inspection(
            status=status, credentials=credentials, uid=uid, gid=gid
        )
    return {
        "inventory": observed,
        **keyboard,
        **(
            {
                "display_backend": "stock-labwc",
                "native_input": status,
                "shortcut_input": shortcut,
            }
            if native
            else (
                {
                    "display_backend": "xwayland-openbox",
                    "legacy_input": legacy_transport,
                }
                if legacy_transport
                else {}
            )
        ),
        "credentials": credentials,
        "supervisor_pid": status.get("pid"),
        "effective_seccomp": _SECCOMP_FILTER,
        "uinput": [os.major(uinput.st_rdev), os.minor(uinput.st_rdev)],
        "uinput_actors": actors,
        "approved_process_ids": (
            [credential["pid"] for credential in credentials]
            if native
            else status.get("approved_process_ids")
        ),
        "userdata": {
            "link": "/home/retro/userdata",
            "identity": [
                userdata_info.st_dev,
                userdata_info.st_ino,
                userdata_info.st_uid,
            ],
        },
    }
