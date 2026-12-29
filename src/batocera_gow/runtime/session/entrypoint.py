"""Own privileged startup preparation and the complete session handoff."""

import json
import os
import shutil
import socket
import stat
import subprocess
import tempfile
import time
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.project_debug import debug_value
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .configuration import executable, fail
from .environment import initialize_library_cache
from .identity import account, identity, session_resolution
from .labwc import NativeSession
from .process import launch_process
from .state import real_directory

HERE = RUNTIME_ROOT


def connect_wayland(env: Mapping[str, str]) -> socket.socket:
    """Return an owned connection before privilege drop without chmodding Wolf."""
    display = env.get("WAYLAND_DISPLAY")
    if not display:
        fail("Wolf WAYLAND_DISPLAY is missing")
    path = Path(env["XDG_RUNTIME_DIR"]) / display
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.settimeout(5)
        connection.connect(str(path))
        # The C socket method accepts its blocking flag positionally only.
        connection.setblocking(True)  # noqa: FBT003
    except OSError:
        connection.close()
        raise
    else:
        return connection


def entrypoint(command: Sequence[str], selection: ImageSelection) -> None:
    """Prepare root-owned startup and transfer the session to the app identity.

    Private transients are removed if preparation or exec fails. Successful exec
    transfers them to the disposable session container, not persistent userdata.
    """
    env = dict(os.environ)
    env["GOW_DEBUG"] = debug_value(env)
    with ExitStack() as cleanup:
        _entrypoint(command, env, cleanup, selection)


def _unlink_owned(path: Path, device: int, inode: int) -> None:
    """Remove a transient only while it still names the file this attempt made."""
    try:
        current = path.lstat()
    except FileNotFoundError:
        return
    if (current.st_dev, current.st_ino) == (device, inode):
        path.unlink()


def _remove_owned_directory(path: Path, device: int, inode: int) -> None:
    """Remove a private transient only if its original directory still exists."""
    try:
        current = path.lstat()
    except FileNotFoundError:
        return
    if stat.S_ISDIR(current.st_mode) and (current.st_dev, current.st_ino) == (
        device,
        inode,
    ):
        shutil.rmtree(path)


def _supplementary_groups(gid: int, selection: ImageSelection) -> list[int]:
    """Derive only the selected branch's actual exposed device groups."""
    groups = {gid}
    for pattern in (
        "input/*",
        "hidraw*",
        "dri/*",
        "nvidia*",
        *(("uinput",) if selection.display_backend == "xwayland-openbox" else ()),
    ):
        for node in Path("/dev").glob(pattern):
            info = node.stat()
            if stat.S_ISCHR(info.st_mode) and (
                info.st_gid != 0 or selection.display_backend == "xwayland-openbox"
            ):
                groups.add(info.st_gid)
    return sorted(groups)


def _native_mode(
    env: dict[str, str],
    runtime: Path,
    cleanup: ExitStack,
    *,
    uid: int,
    gid: int,
) -> None:
    """Publish producer-lifetime authority before starting any unprivileged actor."""
    mode = ProducerMode.from_environment(env)
    mode_file = Path("/run/gow-full-x86-producer.json")
    with mode_file.open("x", encoding="utf-8") as stream:
        created = os.fstat(stream.fileno())
        cleanup.callback(_unlink_owned, mode_file, created.st_dev, created.st_ino)
        json.dump(
            {"width": mode.width, "height": mode.height, "refresh": mode.refresh},
            stream,
        )
    mode_file.chmod(0o644)
    receipts = runtime / "resolution-adapter"
    receipts.mkdir(mode=0o700)
    os.chown(receipts, uid, gid)
    env.update(
        GOW_SESSION_MODE_FILE=str(mode_file),
        GOW_RESOLUTION_RECEIPT_DIR=str(receipts),
    )


def _prepare_x11_socket_directory() -> None:
    """Keep the shared stock/project X11 socket directory root-controlled."""
    x11 = Path("/tmp/.X11-unix")  # noqa: S108 - X11's standard private-container socket directory.
    x11.mkdir(mode=0o1777, exist_ok=True)
    real_directory(x11)
    if x11.stat().st_uid != 0:
        fail("X11 socket directory must belong to root")
    x11.chmod(0o1777)


def _record_session_runtime(
    runtime: Path,
    *,
    uid: int,
    gid: int,
    selection: ImageSelection,
    cleanup: ExitStack,
) -> None:
    """Publish the session's actual runtime/display identity with owned cleanup."""
    metadata = Path("/run/gow-full-x86-session.json")
    with metadata.open("x", encoding="utf-8") as stream:
        created = os.fstat(stream.fileno())
        cleanup.callback(_unlink_owned, metadata, created.st_dev, created.st_ino)
        json.dump(
            {
                "runtime": str(runtime),
                "display": ":0"
                if selection.display_backend == "xwayland-openbox"
                else "",
                "xauthority": str(runtime / "Xauthority")
                if selection.display_backend == "xwayland-openbox"
                else "",
                "puid": uid,
                "pgid": gid,
                **(
                    {"display_backend": selection.display_backend}
                    if selection.display_backend == "stock-labwc"
                    else {}
                ),
            },
            stream,
            sort_keys=True,
        )
        stream.write("\n")
    metadata.chmod(0o644)


def _entrypoint(
    command: Sequence[str],
    env: dict[str, str],
    cleanup: ExitStack,
    selection: ImageSelection,
) -> None:
    uid, gid = identity(env)
    user = account(uid, gid)
    initialize_library_cache()
    if selection.display_backend == "xwayland-openbox":
        # Only the old Xwayland synthetic mode list needs this container limit.
        subprocess.run(  # noqa: S603
            [
                executable("batocera-settings-set"),
                "-f",
                "/boot/batocera-boot.conf",
                "es.resolution",
                session_resolution(env),
            ],
            check=True,
            timeout=10,
        )
    # The immutable staged launcher invokes only the maintained state initializer.
    subprocess.run([str(HERE / "init-state.sh")], env=env, check=True)  # noqa: S603
    # Wolf's shared socket runtime is never chmod/chowned. Application and bus
    # transients use a distinct private directory; Xwayland keeps the parent.
    parent = env.get("XDG_RUNTIME_DIR")
    if not parent or not Path(parent).is_absolute() or not Path(parent).is_dir():
        fail("Wolf XDG_RUNTIME_DIR is missing")
    runtime = Path(tempfile.mkdtemp(prefix="gow-full-x86-", dir="/tmp"))
    created_runtime = runtime.lstat()
    cleanup.callback(
        _remove_owned_directory, runtime, created_runtime.st_dev, created_runtime.st_ino
    )
    runtime.chmod(0o700)
    os.chown(runtime, uid, gid)
    _record_session_runtime(
        runtime, uid=uid, gid=gid, selection=selection, cleanup=cleanup
    )
    env.update(
        GOW_CHILD_RUNTIME=str(runtime), USER=user, LOGNAME=user, HOME="/userdata/system"
    )
    groups = _supplementary_groups(gid, selection)
    stock_run = Path("/var/run")
    stock_run.mkdir(parents=True, exist_ok=True)
    real_directory(stock_run)
    if selection.display_backend == "stock-labwc":
        # Confined stock services persist contexts here; evmapy has its own dir.
        stock_run.chmod(0o1777)
    else:
        os.chown(stock_run, uid, gid)
    for path in (
        Path("/var/run/evmapy"),
        Path("/var/run/batocera-overlays"),
        Path("/var/run/squashfs"),
    ):
        path.mkdir(parents=True, exist_ok=True)
        real_directory(path)
        os.chown(path, uid, gid)
    for path in (Path("/var/run/evmapy/merged.keys"), Path("/var/run/hud.config")):
        if path.is_symlink():
            fail("unexpected transient symlink: " + str(path))
        path.touch(exist_ok=True)
        os.chown(path, uid, gid)
    _prepare_x11_socket_directory()
    # Wolf's socket can be root-owned without write access for the app UID.
    # Pass a connected descriptor to Xwayland, never loosen the shared socket.
    with connect_wayland(env) as connection:
        if selection.display_backend == "stock-labwc":
            _native_mode(env, runtime, cleanup, uid=uid, gid=gid)
            # Parent recipes keep this exact initialization and NativeSession.
            # Their explicit root observer records only owned scenario facts.
            from batocera_gow.runtime.diagnostics.parent_input.startup import (  # noqa: PLC0415 - selected native integration and runtime imports form an invocation-only cycle.
                parent_recipe,
                session_for,
                settled,
            )

            recipe = parent_recipe(command)
            session = (
                session_for(recipe)
                if recipe is not None
                else NativeSession(
                    process_factory=launch_process,
                    monotonic=time.monotonic,
                    sleep=time.sleep,
                )
            )
            status = 1
            try:
                status = session.run(
                    command=command,
                    env=env,
                    selection=selection,
                    uid=uid,
                    gid=gid,
                    groups=sorted(groups),
                    parent=connection,
                )
            finally:
                if recipe is not None:
                    settled(session, status=status)
            raise SystemExit(status)
        connection.set_inheritable(True)
        env["WAYLAND_SOCKET"] = str(connection.fileno())
        # Exec the configured privilege-drop tool, preserving argv without a shell.
        os.execve(  # noqa: S606
            env["GOW_SETPRIV"],
            [
                env["GOW_SETPRIV"],
                "--reuid",
                str(uid),
                "--regid",
                str(gid),
                "--groups",
                ",".join(map(str, sorted(groups))),
                "--",
                str(HERE / "session.sh"),
                *command,
            ],
            env,
        )
