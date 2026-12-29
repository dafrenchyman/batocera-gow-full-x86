"""Admit root-seeded request bindings through pinned home/control directories."""

import json
import os
import re
import stat
from collections.abc import Mapping
from contextlib import ExitStack
from pathlib import Path

from .admission import DiagnosticError, read_root_control_file
from .control import (
    KEYBOARD_MAX_MESSAGE,
    keyboard_control_object,
    keyboard_control_pairs,
)
from .lease import require_input_lease
from .processes import native_init_identity

HOME = Path("/home/retro")
CONTROL_FILE_MODE = 0o600
TRANSPORT_MODE = "stock-eight"


def filesystem_identity(info: os.stat_result) -> list[int]:
    """Return the same owner/type inode pin used by the host's native state."""
    return [
        info.st_dev,
        info.st_ino,
        stat.S_IFMT(info.st_mode),
        info.st_uid,
        info.st_gid,
    ]


def load_native_request(
    env: Mapping[str, str], *, prefix: str, filename: str, home: Path = HOME
) -> dict[str, object]:
    """Read a fixed root-seeded diagnostic binding through pinned directories.

    Callers supply installed literal names, never request-controlled paths. The
    host seeds the file only after independent owned-container inspection.
    """
    with ExitStack() as handles:
        directory = os.open(
            home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        handles.callback(os.close, directory)
        control = os.open(
            ".native-control",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
        handles.callback(os.close, control)
        info = os.fstat(control)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = "Unsafe root keyboard control directory"
            raise DiagnosticError(message)
        # Resolve through the pinned directory descriptors, not a second path walk.
        control_path = Path(f"/proc/self/fd/{control}")
        raw, request_info = read_root_control_file(
            control_path / filename, KEYBOARD_MAX_MESSAGE
        )
        if stat.S_IMODE(request_info.st_mode) != CONTROL_FILE_MODE:
            message = "Keyboard request must be root-only"
            raise DiagnosticError(message)
        value = keyboard_control_object(
            json.loads(raw, object_pairs_hook=keyboard_control_pairs)
        )
        expected = {
            "run_id": env.get(prefix + "_RUN"),
            "image": env.get(prefix + "_IMAGE"),
            "build_id": env.get(prefix + "_BUILD_ID"),
            "token": env.get(prefix + "_OWNER"),
        }
        keys = {"schema", "container_id", "home", "control", "init", *expected}
        if (
            set(value) != keys
            or type(value.get("schema")) is not int
            or value["schema"] != 1
            or any(not text or value.get(key) != text for key, text in expected.items())
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", str(value.get("run_id")))
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", str(value.get("image")))
            or not re.fullmatch(r"[0-9a-f]{64}", str(value.get("container_id")))
            or not re.fullmatch(r"[0-9a-f]{32}", str(value.get("build_id")))
            or value.get("home") != filesystem_identity(os.fstat(directory))
            or value.get("control") != filesystem_identity(info)
            or value.get("init") != native_init_identity()
        ):
            message = "Keyboard request binding differs from owned native session"
            raise DiagnosticError(message)
        marker, _ = read_root_control_file(
            Path(f"/proc/self/fd/{directory}/.native-owner"), KEYBOARD_MAX_MESSAGE
        )
        if marker != str(value["token"]).encode():
            message = "Keyboard owner marker differs"
            raise DiagnosticError(message)
        return value


def transport_binding(
    env: Mapping[str, str], home: Path | None = None
) -> dict[str, object]:
    """Require the actual root-seeded receiver binding and renewable lease."""
    home = HOME if home is None else home
    if env.get("GOW_NATIVE_TRANSPORT") != TRANSPORT_MODE:
        message = "Installed transport probe has no bound diagnostic grant"
        raise PermissionError(message)
    binding = load_native_request(
        env, prefix="GOW_NATIVE_TRANSPORT", filename="transport-request.json", home=home
    )
    require_input_lease(home / ".native-control/lease")
    return binding
