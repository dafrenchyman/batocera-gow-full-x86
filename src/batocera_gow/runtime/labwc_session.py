# pyright: reportImportCycles=false
# The resolution collector re-enters runtime only through deferred ready-state
# imports in native_diagnostics/native_frontend, after session APIs initialize.
"""Own stock LabWC with native parent input and one stock final evdev source."""

import errno
import json
import os
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack, suppress
from pathlib import Path
from typing import TextIO
from xml.etree import ElementTree as ET

from .input_transport import (
    OwnedProcess,
    Source,
    final_input_descriptors,
    live,
    process_stat,
    sysname,
    write_status,
)
from .integration_cases import native_session_command
from .native_diagnostics import (
    bus_connection_identity,
    native_keyboard_inspection,
    stock_shortcut_inspection,
)
from .native_keyboard import KeyboardDiagnostic, prepare_keyboard_inspection
from .native_transport_diagnostic import TRANSPORT_MODE
from .project_debug import debug_value
from .resources import RUNTIME_ROOT
from .selection import ImageSelection
from .session_environment import (
    normalize_audio,
    nvidia_environments,
    require_alsa_pulse,
)
from .session_process import ProcessSupervisor
from .stock_game_hook import install_hook
from .stock_shortcut_service import StockShortcutService, prepare_shortcut_directory
from .system_override import publish_absent_config
from .wolf_udev import WolfUdevHome

DISPLAY_SHUTDOWN_GRACE = 6
MAX_RULES_XML_BYTES = 2 * 1024 * 1024


def native_environment(env: Mapping[str, str], runtime: Path) -> dict[str, str]:
    """Return stock-native defaults without legacy forced toolkit selections.

    The compositor will populate its children's actual inner DISPLAY and
    WAYLAND_DISPLAY. The parent's socket must never reach a native client.
    """
    result = dict(env)
    result["GOW_DEBUG"] = debug_value(env)
    for name in (
        "DISPLAY",
        "XAUTHORITY",
        "WAYLAND_SOCKET",
        "WAYLAND_DISPLAY",
        "SWAYSOCK",
        "SDL_VIDEODRIVER",
        "SDL_VIDEO_DRIVER",
        "QT_QPA_PLATFORM",
        "GOW_MESA_DRIVERS",
        "GOW_BRIDGE_LIBRARY_PATH",
        "LIBGL_DRIVERS_PATH",
    ):
        result.pop(name, None)
    result.update(
        XDG_RUNTIME_DIR=str(runtime),
        XDG_SESSION_TYPE="wayland",
        XDG_CURRENT_DESKTOP="labwc",
        HOME="/userdata/system",
        PATH=str(RUNTIME_ROOT / "resolution-bin")
        + ":"
        + str(RUNTIME_ROOT / "native-bin")
        + ":"
        + result.get("PATH", "/usr/bin:/bin"),
    )
    return result


def select_gpu(
    *,
    requested: str | None = None,
    devices: Path = Path("/dev/dri"),
    sysfs: Path = Path("/sys/class/drm"),
) -> tuple[Path, Path]:
    """Require the exposed primary/render pair to resolve to the same GPU."""
    renders = sorted(path for path in devices.glob("renderD*") if path.is_char_device())
    if requested is not None:
        render = Path(requested)
        if render not in renders:
            message = "Requested native render device is not exposed"
            raise RuntimeError(message)
    elif len(renders) == 1:
        render = renders[0]
    else:
        message = "Native display requires one explicit exposed render device"
        raise RuntimeError(message)
    render_device = (sysfs / render.name / "device").resolve(strict=True)
    primaries = [
        path
        for path in devices.glob("card[0-9]*")
        if path.is_char_device()
        and (sysfs / path.name / "device").resolve(strict=True) == render_device
    ]
    if len(primaries) != 1:
        message = "Native display requires the matching exposed primary GPU node"
        raise RuntimeError(message)
    return primaries[0], render


def reject_raw_input_access(path: Path = Path("/dev/uinput")) -> None:
    """Check the actual dropped application cannot open the raw UInput node."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EPERM):
            return
        raise
    else:
        os.close(descriptor)
        message = "Unprivileged native application unexpectedly has raw UInput access"
        raise RuntimeError(message)


def privilege_command(
    *,
    executable: str,
    uid: int,
    gid: int,
    groups: Sequence[int],
    command: Sequence[str],
) -> list[str]:
    """Select the exact unprivileged app account without retaining capabilities."""
    if uid <= 0 or gid <= 0 or 0 in groups:
        message = "Native application identity and groups must be unprivileged"
        raise ValueError(message)
    return [
        executable,
        "--reuid",
        str(uid),
        "--regid",
        str(gid),
        "--groups",
        ",".join(map(str, sorted(set(groups) | {gid}))),
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "--bounding-set=-all",
        "--no-new-privs",
        "--",
        *command,
    ]


def stock_privilege_invocation(
    *,
    privilege_prefix: Sequence[str],
    command: Sequence[str],
    env: Mapping[str, str],
) -> tuple[list[str], dict[str, str]]:
    """Restore stock loader values only after the Nix utility drops privilege."""
    utility_env = dict(env)
    assignments = [
        name + "=" + utility_env.pop(name)
        for name in ("LD_PRELOAD", "LD_LIBRARY_PATH")
        if name in utility_env
    ]
    argv = list(privilege_prefix)
    if assignments:
        argv.extend(("/usr/bin/env", "--"))
        argv.extend(assignments)
    argv.extend(command)
    return argv, utility_env


def prepare_parent_pointer(
    *,
    env: Mapping[str, str],
    library: Path = RUNTIME_ROOT / "native-parent-input/parent-pointer.so",
    executable: Path = Path("/usr/bin/labwc"),
) -> dict[str, str]:
    """Prepare the release-pinned library for the compositor process only.

    This checks public version metadata, not stock binary provenance or behavior.
    The constructor checks required exports and restores the original loader
    environment before LabWC can exec descendants. The returned values must go
    through stock_privilege_invocation, never into a privilege helper's loader.
    """
    if not library.is_file():
        message = "Native parent-input compatibility library is missing"
        raise RuntimeError(message)
    # Metadata inspection, not a startup behavioral exercise.
    result = subprocess.run(  # noqa: S603 - exact stock executable, no shell.
        args=[str(executable), "--version"],
        env=dict(env),
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    if not re.fullmatch(
        r"labwc 0\.20\.2(?: \([^\r\n]*\))? wlroots-0\.20\.2\n?",
        result.stdout,
    ):
        message = "Parent-input compatibility requires LabWC 0.20.2 with wlroots-0.20.2"
        raise RuntimeError(message)
    prepared = dict(env)
    prepared.pop("GOW_PARENT_POINTER_ORIGINAL_PRELOAD", None)
    original = prepared.get("LD_PRELOAD")
    if original is not None:
        prepared["GOW_PARENT_POINTER_ORIGINAL_PRELOAD"] = original
    prepared["GOW_PARENT_POINTER_PREPARED"] = "labwc-0.20.2/wlroots-0.20.2"
    prepared["LD_PRELOAD"] = str(library) + (":" + original if original else "")
    return prepared


def system_bus_configuration(path: Path, uid: int) -> str:
    """Permit stock context changes without root or direct shortcut injection.

    The service uses the app UID after creating its nondumpable retained UIFD.
    This private bus exposes neither a host bus nor root command execution.
    """
    return (
        "<busconfig><type>system</type><listen>unix:path="
        + str(path)
        + "</listen><auth>EXTERNAL</auth>"
        '<policy context="default"><allow user="root"/><allow user="' + str(uid) + '"/>'
        '<deny own="*"/><deny send_destination="*"/><deny receive_sender="*"/></policy>'
        '<policy user="root"><allow send_destination="org.freedesktop.DBus"/>'
        '<allow receive_sender="*"/>'
        '<allow send_type="method_return" send_requested_reply="true"/>'
        '<allow send_type="error" send_requested_reply="true"/></policy>'
        "<include>/usr/share/dbus-1/system.d/hotkeygen.conf</include>"
        '<policy user="' + str(uid) + '"><allow own="org.batocera.Hotkeygen"/>'
        '<allow send_destination="org.freedesktop.DBus"/><allow receive_sender="*"/>'
        '<allow send_type="method_return" send_requested_reply="true"/>'
        '<allow send_type="error" send_requested_reply="true"/></policy>'
        '<policy user="'
        + str(uid)
        + '"><allow send_destination="org.freedesktop.DBus"/>'
        '<allow receive_sender="org.freedesktop.DBus"/>'
        '<allow send_destination="org.batocera.Hotkeygen" '
        'send_interface="org.batocera.Hotkeygen" '
        'send_path="/" send_member="SetContext" send_type="method_call"/>'
        '<allow send_destination="org.batocera.Hotkeygen" '
        'send_interface="org.batocera.Hotkeygen" '
        'send_path="/" send_member="SetDefaultContext" send_type="method_call"/>'
        '<allow receive_type="method_return" receive_requested_reply="true"/>'
        '<allow receive_type="error" receive_requested_reply="true"/>'
        "</policy></busconfig>"
    )


def _rules_directory(*, stack: ExitStack, home: Path, uid: int, gid: int) -> int:
    """Open owned rule directories and publish only newly created ownership."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    if not home.is_absolute() or ".." in home.parts or home == Path("/"):
        message = "LabWC requires an absolute initialized profile home"
        raise ValueError(message)
    current = os.open("/", flags)
    stack.callback(os.close, current)
    for ancestor in home.parts[1:]:
        current = os.open(path=ancestor, flags=flags, dir_fd=current)
        stack.callback(os.close, current)
    for component in (None, "userdata", "system", ".config", "labwc"):
        if component is not None:
            created = False
            parent = os.fstat(current)
            if component in (".config", "labwc"):
                try:
                    os.mkdir(path=component, mode=0o700, dir_fd=current)
                    created = True
                except FileExistsError:
                    pass
            current = os.open(path=component, flags=flags, dir_fd=current)
            stack.callback(os.close, current)
            if created:
                info = os.fstat(current)
                inherited_gid = (
                    parent.st_gid if parent.st_mode & stat.S_ISGID else os.getegid()
                )
                if (
                    (info.st_uid, info.st_gid) != (os.geteuid(), inherited_gid)
                    or stat.S_IMODE(info.st_mode) & 0o777 != stat.S_IRWXU
                    or os.listdir(current)  # noqa: PTH208 - inspect the pinned directory, not its replaceable path.
                ):
                    message = "New LabWC directory was substituted"
                    raise RuntimeError(message)
                os.fchown(current, uid, gid)
                os.fchmod(current, 0o755)
        info = os.fstat(current)
        if (info.st_uid, info.st_gid) != (uid, gid):
            message = "Unsafe userdata LabWC directory ownership"
            raise RuntimeError(message)
    return current


def _prepare_rules(home: Path, uid: int, gid: int, stock_rules: Path) -> Path:
    """Pin userdata before root reads or creates an absent user rule file."""
    with ExitStack() as stack:
        current = _rules_directory(stack=stack, home=home, uid=uid, gid=gid)
        try:
            descriptor = os.open(
                path="rc.xml", flags=os.O_PATH | os.O_NOFOLLOW, dir_fd=current
            )
        except FileNotFoundError:
            disposition = publish_absent_config(
                current=current,
                expected=stock_rules.read_bytes(),
                uid=uid,
                gid=gid,
                override_name="rc.xml",
            )
            if disposition != "installed":
                message = "LabWC rules appeared during startup; preserving destination"
                raise RuntimeError(message) from None
        else:
            stack.callback(os.close, descriptor)
            info = os.fstat(descriptor)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or (info.st_uid, info.st_gid) != (uid, gid)
            ):
                message = "Unsafe userdata LabWC rules"
                raise RuntimeError(message)
    return home / "userdata/system/.config/labwc/rc.xml"


def _transport_rules(home: Path, uid: int, gid: int) -> str:
    """Project original no-repeat diagnostic policy without changing user rules."""
    with ExitStack() as stack:
        current = _rules_directory(stack=stack, home=home, uid=uid, gid=gid)
        descriptor = os.open(
            "rc.xml", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=current
        )
        stream = stack.enter_context(os.fdopen(descriptor, "rb"))
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or (info.st_uid, info.st_gid) != (uid, gid)
        ):
            message = "Unsafe userdata LabWC rules"
            raise RuntimeError(message)
        data = stream.read(MAX_RULES_XML_BYTES + 1)
    if len(data) > MAX_RULES_XML_BYTES:
        message = "LabWC diagnostic rules exceed the bounded XML input size"
        raise RuntimeError(message)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        message = "LabWC diagnostic rules require UTF-8 XML"
        raise RuntimeError(message) from error
    upper = text.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        message = "LabWC diagnostic rules contain unsupported XML declarations"
        raise RuntimeError(message)
    root = ET.fromstring(text)  # noqa: S314 - bounded UTF-8; DTD/entities rejected.
    keyboard = root.find("keyboard")
    if keyboard is None:
        keyboard = ET.SubElement(root, "keyboard")
    repeat = keyboard.find("repeatRate")
    if repeat is None:
        repeat = ET.SubElement(keyboard, "repeatRate")
    repeat.text = "0"
    return ET.tostring(root, encoding="unicode")


def prepare_config(  # noqa: PLR0913 - owned paths, app identity and diagnostic selector.
    runtime: Path,
    uid: int,
    gid: int,
    *,
    home: Path,
    stock_rules: Path,
    transport_mode: str | None = None,
) -> Path:
    """Use stock/user rules without physical-display autostart or root path races.

    Existing userdata bytes and ownership remain untouched. Root pins every
    userdata ancestor without following links, then creates only an absent file
    through the existing exclusive publication boundary.
    """
    if transport_mode not in (None, TRANSPORT_MODE):
        message = "Unsupported native transport diagnostic"
        raise ValueError(message)
    rules = _prepare_rules(home=home, uid=uid, gid=gid, stock_rules=stock_rules)
    diagnostic_rules = (
        _transport_rules(home, uid, gid) if transport_mode is not None else None
    )
    config = runtime / "labwc"
    config.mkdir(mode=0o700)
    descriptor = os.open(config, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        parent = runtime.stat()
        inherited_gid = parent.st_gid if parent.st_mode & stat.S_ISGID else os.getegid()
        if (
            (info.st_uid, info.st_gid) != (os.geteuid(), inherited_gid)
            or stat.S_IMODE(info.st_mode) & 0o777 != stat.S_IRWXU
            or os.listdir(descriptor)  # noqa: PTH208 - only the pinned fresh directory may receive root writes.
        ):
            message = "Transient LabWC configuration directory was substituted"
            raise RuntimeError(message)
        names: tuple[str, ...] = ("autostart", "shutdown", "environment")
        if transport_mode is None:
            os.symlink(src=str(rules), dst="rc.xml", dir_fd=descriptor)
        else:
            names = (*names, "rc.xml")
        for name in names:
            child = os.open(
                path=name,
                flags=os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                mode=0o600,
                dir_fd=descriptor,
            )
            with os.fdopen(child, "w", encoding="utf-8") as stream:
                os.fchown(stream.fileno(), uid, gid)
                if name == "rc.xml" and diagnostic_rules is not None:
                    stream.write(diagnostic_rules)
        os.fchown(descriptor, uid, gid)
    finally:
        os.close(descriptor)
    return config


def wait_for_compositor_exit(
    compositor: subprocess.Popen[bytes],
    log: TextIO,
    *,
    observe_clean_exit: bool = False,
) -> int:
    """Report bounded owned output without changing the original status."""
    status = compositor.wait()
    if type(status) is not int:
        message = "Owned compositor exit status is not an actual integer"
        raise RuntimeError(message)
    if not status and not observe_clean_exit:
        return status
    # Parent fixtures drain stderr after exit. Keep the extra clean-exit
    # sample small; ordinary nonzero failure reporting keeps its old bound.
    limit = 4096 if not status else 16384
    try:
        tail = os.pread(
            log.fileno(), limit, max(0, os.fstat(log.fileno()).st_size - limit)
        )
    except OSError as error:
        sys.stderr.write(f"Cannot read owned LabWC failure log: {error}\n")
    else:
        if tail or observe_clean_exit:
            sys.stderr.write(
                f"LabWC exited with status {status}; owned log tail:\n"
                + tail.decode("utf-8", errors="replace")
                + "\n"
            )
    return status


def prepare_native_environment(
    env: Mapping[str, str],
    runtime: Path,
    root_runtime: Path,
    uid: int,
    gid: int,
) -> dict[str, str]:
    """Preserve real GPU/loader/audio assembly and publish its matched node pair."""
    _, injected = nvidia_environments(env=env, runtime=runtime, role="native-gles")
    require_alsa_pulse()
    normalize_audio(injected)
    app = native_environment(injected, runtime)
    primary, render = select_gpu(requested=env.get("WLR_RENDER_DRM_DEVICE"))
    app["WLR_RENDER_DRM_DEVICE"] = str(render)
    (root_runtime / "gpu.json").write_text(
        json.dumps({"primary": str(primary), "render": str(render)}) + "\n",
        encoding="utf-8",
    )
    for directory in runtime.rglob("*"):
        os.chown(directory, uid, gid, follow_symlinks=False)
    return app


def prepare_private_udev_directory(directory: Path) -> None:
    """Require owned root-controlled data and no existing service endpoint."""
    directory.mkdir(mode=0o755, exist_ok=True)
    with ExitStack() as resources:
        descriptor = os.open(
            directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        resources.callback(os.close, descriptor)
        info = os.fstat(descriptor)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = "Private udev directory is not root-controlled"
            raise RuntimeError(message)
        try:
            os.stat("control", dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            message = "Refusing an existing udev control endpoint"
            raise RuntimeError(message)
        with suppress(FileExistsError):
            os.mkdir(path="data", mode=0o755, dir_fd=descriptor)
        data = os.open(
            "data",
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=descriptor,
        )
        resources.callback(os.close, data)
        info = os.fstat(data)
        if info.st_uid != 0 or info.st_mode & 0o022:
            message = "Private udev data is not root-controlled"
            raise RuntimeError(message)


def _primary_arguments(command: Sequence[str]) -> list[bytes]:
    return [
        os.fsencode(sys.executable),
        os.fsencode(RUNTIME_ROOT / "runtime.py"),
        b"native-client",
        *(os.fsencode(argument) for argument in command),
    ]


def _primary_admitted(
    primary: OwnedProcess, *, command: Sequence[str], uid: int
) -> bool:
    """Validate the exact direct-child role once, before retaining its process pin."""
    if not primary.valid():
        return False
    root = Path(f"/proc/{primary.pid}")
    try:
        valid = (
            primary.valid()
            and root.stat().st_uid == uid
            and root.joinpath("cmdline").read_bytes().split(b"\0")[:-1]
            == _primary_arguments(command)
            and root.joinpath("exe").samefile(sys.executable)
            and primary.valid()
        )
    except (FileNotFoundError, ProcessLookupError):
        if not primary.valid():
            return False
        raise
    if not valid:
        if not primary.valid():
            return False
        message = "Owned LabWC primary client identity changed"
        raise RuntimeError(message)
    return True


def _pin_primary(
    compositor: OwnedProcess, *, command: Sequence[str], uid: int
) -> OwnedProcess | None:
    """Pin only the actual direct native-client child, never an application child."""
    children = Path(f"/proc/{compositor.pid}/task/{compositor.pid}/children")
    try:
        identifiers = children.read_text(encoding="ascii").split()
    except FileNotFoundError:
        return None
    for identifier in identifiers:
        try:
            root = Path(f"/proc/{identifier}")
            if root.joinpath("cmdline").read_bytes().split(b"\0")[:-1] != (
                _primary_arguments(command)
            ):
                continue
            primary = OwnedProcess(int(identifier), compositor)
        except (FileNotFoundError, ProcessLookupError):
            continue
        try:
            if _primary_admitted(primary, command=command, uid=uid):
                return primary
        except BaseException:
            primary.close()
            raise
        primary.close()
    return None


def owned_compositor_live(
    compositor: subprocess.Popen[bytes],
    pin: OwnedProcess,
) -> bool:
    """Check the pinned compositor and distinguish completed exit from identity loss.

    Return false only when the original child supplies an exit status. Raise
    RuntimeError if the pin no longer matches and the child has not exited.
    """
    if compositor.pid != pin.pid:
        message = "Owned compositor identity changed"
        raise RuntimeError(message)
    if pin.valid():
        return True
    status = compositor.poll()
    if type(status) is int:
        # A normal primary client can end between the loop poll and this guard.
        # The owned child still supplies its real zero, nonzero or signal status.
        return False
    message = "Owned compositor identity changed"
    raise RuntimeError(message)


def _settle_compositor(
    compositor: subprocess.Popen[bytes], pin: OwnedProcess
) -> int | None:
    """Use the existing owned shutdown bound, then collect actual terminal status."""
    try:
        return compositor.wait(timeout=DISPLAY_SHUTDOWN_GRACE)
    except subprocess.TimeoutExpired:
        # A timeout boundary is not an atomic scheduling cutoff.
        if not owned_compositor_live(compositor, pin):
            return compositor.poll()
        return None


def _final_keyboard_valid(source: Source, *, keyboard_diagnostic: bool) -> bool:
    with stock_shortcut_inspection():
        if keyboard_diagnostic:
            with native_keyboard_inspection():
                return source.valid()
        return source.valid()


class NativeSession(ProcessSupervisor):
    """Keep privileged input setup separate from unprivileged stock display actors."""

    _keyboard: KeyboardDiagnostic | None = None
    _shortcut: StockShortcutService | None = None

    def run(  # noqa: PLR0913 - validated selection, exact app identity, producer connection and command remain explicit.
        self,
        *,
        command: Sequence[str],
        env: Mapping[str, str],
        selection: ImageSelection,
        uid: int,
        gid: int,
        groups: Sequence[int],
        parent: socket.socket,
    ) -> int:
        """Borrow the root-preconnected Wolf socket and own every allocated child."""
        if selection.display_backend != "stock-labwc":
            message = "Native session requires the validated stock-labwc selection"
            raise ValueError(message)
        keyboard_mode = env.get("GOW_NATIVE_KEYBOARD")
        if keyboard_mode not in (None, "key-menu-once"):
            message = "Unsupported native keyboard diagnostic mode"
            raise ValueError(message)
        transport_mode = env.get("GOW_NATIVE_TRANSPORT")
        if transport_mode not in (None, TRANSPORT_MODE) or (
            transport_mode is not None and keyboard_mode is not None
        ):
            message = "Unsupported or overlapping native transport diagnostic"
            raise ValueError(message)
        self._keyboard = None
        self._shortcut = None
        runtime = Path(env["GOW_CHILD_RUNTIME"])
        root_runtime = Path("/run/gow-full-x86-native")
        root_runtime.mkdir(mode=0o755)
        with ExitStack() as resources:
            resources.callback(shutil.rmtree, root_runtime)
            try:
                self.install_signals()
                return self._run(
                    command=command,
                    env=env,
                    uid=uid,
                    gid=gid,
                    groups=groups,
                    parent=parent,
                    runtime=runtime,
                    root_runtime=root_runtime,
                    resources=resources,
                )
            finally:
                try:
                    # The diagnostic must release and prove revocation while the
                    # unchanged stock daemon and SAME final are still running.
                    if self._keyboard is not None:
                        self._keyboard.close()
                finally:
                    try:
                        if self._shortcut is not None:
                            self._shortcut.close()
                    finally:
                        self.close(grace=DISPLAY_SHUTDOWN_GRACE)

    def _start_display(  # noqa: PLR0913 - fixed app identity, borrowed parent connection and existing cleanup stack.
        self,
        *,
        command: Sequence[str],
        env: Mapping[str, str],
        app: Mapping[str, str],
        uid: int,
        gid: int,
        groups: Sequence[int],
        parent: socket.socket,
        runtime: Path,
        resources: ExitStack,
    ) -> tuple[subprocess.Popen[bytes], OwnedProcess, TextIO]:
        config = prepare_config(
            runtime=runtime,
            uid=uid,
            gid=gid,
            home=Path("/home/retro"),
            stock_rules=Path("/usr/share/labwc/rc.xml"),
            transport_mode=env.get("GOW_NATIVE_TRANSPORT"),
        )
        display_env = dict(
            app,
            WAYLAND_SOCKET=str(parent.fileno()),
            WLR_BACKENDS="wayland,libinput",
            WLR_WL_OUTPUTS="1",
            WLR_RENDERER="gles2",
            WLR_XWAYLAND="/usr/bin/Xwayland",
            LIBSEAT_BACKEND="builtin",
            SEATD_VTBOUND="0",
            LABWC_UPDATE_ACTIVATION_ENV="",
        )
        client = [
            sys.executable,
            str(RUNTIME_ROOT / "runtime.py"),
            "native-client",
            *command,
        ]
        log = resources.enter_context(
            (runtime / "labwc.log").open("w+", encoding="utf-8")
        )
        compositor_command, compositor_env = stock_privilege_invocation(
            privilege_prefix=privilege_command(
                executable=env["GOW_SETPRIV"],
                uid=uid,
                gid=gid,
                groups=groups,
                command=[],
            ),
            command=[
                "/usr/bin/labwc",
                "-d",
                "-C",
                str(config),
                "-S",
                shlex.join(client),
            ],
            env=prepare_parent_pointer(env=display_env),
        )
        compositor = self.spawn(
            compositor_command,
            compositor_env,
            stdout=log,
            stderr=subprocess.STDOUT,
            pass_fds=(parent.fileno(),),
        )
        compositor_pin = OwnedProcess(compositor.pid)
        resources.callback(compositor_pin.close)
        return compositor, compositor_pin, log

    def _start_stock_services(
        self,
        *,
        app: dict[str, str],
        root_runtime: Path,
        resources: ExitStack,
        identity: tuple[int, int, Sequence[int]],
    ) -> tuple[
        dict[str, str], subprocess.Popen[bytes], subprocess.Popen[bytes], Source
    ]:
        uid, gid, groups = identity
        bus_socket = root_runtime / "bus"
        bus_config = root_runtime / "bus.conf"
        bus_config.write_text(
            system_bus_configuration(path=bus_socket, uid=uid),
            encoding="utf-8",
        )
        app["DBUS_SYSTEM_BUS_ADDRESS"] = "unix:path=" + str(bus_socket)
        service_env = {
            "PATH": "/usr/bin:/usr/sbin:/bin:/sbin",
            "HOME": "/userdata/system",
            "LANG": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "DBUS_SYSTEM_BUS_ADDRESS": app["DBUS_SYSTEM_BUS_ADDRESS"],
        }
        bus = self.spawn(
            [
                "dbus-daemon",
                "--nofork",
                "--nopidfile",
                "--config-file=" + str(bus_config),
            ],
            service_env,
        )
        self._wait_path(bus_socket, [bus])
        daemon = self.spawn(
            [
                sys.executable,
                str(RUNTIME_ROOT / "stock_hotkeys.py"),
                str(uid),
                str(gid),
                ",".join(map(str, sorted(set(groups) | {gid}))),
            ],
            service_env,
        )
        daemon_pin = OwnedProcess(daemon.pid)
        resources.callback(daemon_pin.close)
        source = self._final_keyboard(
            daemon_pin=daemon_pin, daemon=daemon, bus=bus, gid=gid
        )
        resources.callback(source.close)
        self._wait_service(
            bus=bus, daemon=daemon, daemon_pin=daemon_pin, uid=uid, env=service_env
        )
        return service_env, bus, daemon, source

    def _run(  # noqa: C901, PLR0912, PLR0913, PLR0915 - one owned supervision transaction retains primary/compositor status, input admission and teardown ordering.
        self,
        *,
        command: Sequence[str],
        env: Mapping[str, str],
        uid: int,
        gid: int,
        groups: Sequence[int],
        parent: socket.socket,
        runtime: Path,
        root_runtime: Path,
        resources: ExitStack,
    ) -> int:
        app = prepare_native_environment(
            env=env, runtime=runtime, root_runtime=root_runtime, uid=uid, gid=gid
        )
        udev = self.start_private_udev(
            executable=env["GOW_SETPRIV"],
            env=app,
            resources=resources,
            log=resources.enter_context(
                (runtime / "udevd.log").open("w", encoding="utf-8")
            ),
        )
        service_env, bus, daemon, source = self._start_stock_services(
            app=app,
            root_runtime=root_runtime,
            resources=resources,
            identity=(uid, gid, groups),
        )
        prepare_shortcut_directory(uid=uid, gid=gid)
        hook = install_hook(
            home=Path("/home/retro"),
            uid=uid,
            gid=gid,
            asset=RUNTIME_ROOT / "stock_game_hook.py",
        )
        if not hook.get("effective_executable"):
            message = "Stock hook conflict prevents executable installation"
            raise RuntimeError(message)
        compositor, compositor_pin, log = self._start_display(
            command=command,
            env=env,
            app=app,
            uid=uid,
            gid=gid,
            groups=groups,
            parent=parent,
            runtime=runtime,
            resources=resources,
        )

        def removal_log(event: str, name: str) -> list[str]:
            log.flush()
            with (runtime / "labwc.log").open(
                encoding="utf-8", errors="replace"
            ) as stream:
                lines = stream.read(1024 * 1024).splitlines()
            return [
                line
                for line in lines
                if (event in line or name in line)
                and any(word in line.lower() for word in ("remov", "disconnect"))
            ][-16:]

        self._shortcut = StockShortcutService(
            root=root_runtime,
            uid=uid,
            gid=gid,
            groups=groups,
            env=service_env,
            final=source,
            compositor=compositor_pin,
            check=lambda: self.check([udev, bus, daemon, compositor]),
            diagnostic_env=env,
            terminal_check=lambda: self.check([udev, bus, compositor]),
            removal_log=removal_log,
            final_child=daemon,
        )
        self._shortcut.stock.hook = hook
        if env.get("GOW_NATIVE_KEYBOARD") == "key-menu-once":
            prepare_keyboard_inspection(root_runtime)
        admission_deadline = self._monotonic() + 10
        primary: OwnedProcess | None = None
        admitted = False
        while compositor.poll() is None:
            transport = self._shortcut.transport
            terminal = (
                transport is not None
                and transport.terminal
                and transport.status in ("running", "passed")
            )
            self.check([udev, bus] if terminal else [udev, bus, daemon])
            if not owned_compositor_live(compositor, compositor_pin):
                break
            if primary is None:
                primary = _pin_primary(compositor_pin, command=command, uid=uid)
                if primary is not None:
                    resources.callback(primary.close)
            if primary is not None and not primary.valid():
                # Procfs can enter zombie/empty-argv teardown before pidfd
                # readiness. Stop dispatch now, but accept normal completion
                # only after the original primary and compositor really end.
                status = _settle_compositor(compositor, compositor_pin)
                if status is not None and status != 0:
                    break
                if status is None:
                    message = "LabWC stayed live after its owned primary client stopped"
                    raise RuntimeError(message)
                if live(primary.fd):
                    message = "Owned LabWC primary client identity changed"
                    raise RuntimeError(message)
                break
            if terminal:
                # Only the exact finite transaction can withdraw the final. No
                # normal/emulator path bypasses daemon, device or admission loss.
                self._shortcut.tick()
                self._sleep(0.05)
                continue
            if not _final_keyboard_valid(
                source,
                keyboard_diagnostic=env.get("GOW_NATIVE_KEYBOARD") == "key-menu-once",
            ):
                message = "Owned final keyboard disappeared while LabWC was live"
                raise RuntimeError(message)
            if source.node is None:
                message = "Final keyboard has no owned event node"
                raise RuntimeError(message)
            observed = final_input_descriptors(compositor.pid, source.node.path.stat())
            if not observed and (admitted or self._monotonic() >= admission_deadline):
                # No requests may be admitted after final-input loss. Only the
                # completed original primary establishes ordinary shutdown.
                primary_stopping = primary is not None and not primary.valid()
                if primary_stopping or primary is None:
                    # An unobservably short primary cannot supply admission
                    # success, but must not hide the compositor's real failure.
                    status = _settle_compositor(compositor, compositor_pin)
                    if status is not None and (
                        status != 0 or (primary is not None and not live(primary.fd))
                    ):
                        break
                elif not owned_compositor_live(compositor, compositor_pin):
                    break
                message = "LabWC final keyboard admission is absent"
                raise RuntimeError(message)
            if observed and not admitted:
                write_status(
                    {
                        "ready": True,
                        "worker_connected": False,
                        "display_backend": "stock-labwc",
                        "pid": os.getpid(),
                        "start": process_stat(os.getpid())[1],
                        "app_uid": uid,
                        "app_gid": gid,
                        "sources": [source.summary()],
                        "compositor_pid": compositor.pid,
                        "compositor_start": compositor_pin.start,
                        "final_source_start": source.process.start,
                        "input_fds": observed,
                        "route": "stock-final-keyboard-to-LabWC-libinput",
                        "parent_keyboard_route": "native-parent-seat-to-LabWC-wayland",
                        "parent_pointer_route": "native-parent-seat-to-LabWC-wayland",
                    }
                )
                if env.get("GOW_NATIVE_KEYBOARD") == "key-menu-once":
                    self._keyboard = KeyboardDiagnostic(
                        env={**app, **service_env},
                        uid=uid,
                        gid=gid,
                        focus_command=privilege_command(
                            executable=env["GOW_SETPRIV"],
                            uid=uid,
                            gid=gid,
                            groups=groups,
                            command=[
                                sys.executable,
                                "-m",
                                "batocera_gow.runtime.native_keyboard",
                                "focus",
                            ],
                        ),
                        final=source,
                        compositor=compositor_pin,
                        check=lambda: self.check([udev, bus, daemon, compositor]),
                        root=root_runtime,
                    )
                admitted = True
            if self._keyboard is not None:
                self._keyboard.tick()
            if admitted:
                self._shortcut.tick()
            self._sleep(0.05)
        case_id_index = 3
        parent_diagnostic = (
            len(command) > case_id_index
            and command[case_id_index].startswith("parent-input/")
            and list(command) == native_session_command(command[case_id_index])
        )
        return wait_for_compositor_exit(
            compositor=compositor, log=log, observe_clean_exit=parent_diagnostic
        )

    def start_private_udev(
        self,
        *,
        executable: str,
        env: Mapping[str, str],
        log: TextIO,
        resources: ExitStack,
    ) -> subprocess.Popen[bytes]:
        """Start only this container's capability-free stopped-queue stock service.

        A real existing control endpoint is never adopted or reconfigured. Only
        Wolf2438's exact sentinel in this leased, proven app-state bind can be
        removed before consumers start. The broker remains the initialized-record
        and notification authority; this service only enables the stock libudev
        monitor's actual container subscription.
        """
        directory = Path("/run/udev")
        if os.path.lexists(directory / "control"):
            owner = WolfUdevHome(home=Path("/home/retro"), directory=directory)
            receipt = owner.acquire()
            resources.callback(owner.close)
            log.write("Wolf private udev admission: " + json.dumps(receipt) + "\n")
            log.flush()
        prepare_private_udev_directory(directory)
        service_command, service_env = stock_privilege_invocation(
            privilege_prefix=[
                executable,
                "--inh-caps=-all",
                "--ambient-caps=-all",
                "--bounding-set=-all",
                "--no-new-privs",
                "--",
            ],
            command=["/sbin/udevd", "--resolve-names=never"],
            env=env,
        )
        child = self.spawn(
            service_command,
            service_env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        self._wait_path(directory / "control", [child])
        subprocess.run(
            ["/usr/bin/udevadm", "control", "--timeout=3", "--stop-exec-queue"],
            env=env,
            check=True,
            timeout=5,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        self.check([child])
        return child

    def _wait_service(
        self,
        *,
        bus: subprocess.Popen[bytes],
        daemon: subprocess.Popen[bytes],
        daemon_pin: OwnedProcess,
        uid: int,
        env: Mapping[str, str],
    ) -> None:
        """Require the actual confined daemon to own the private stock service."""
        deadline = self._monotonic() + 5
        while True:
            self.check([bus, daemon])
            if not daemon_pin.valid():
                message = "Stock hotkey service identity changed before readiness"
                raise RuntimeError(message)
            identity = bus_connection_identity(env, "org.batocera.Hotkeygen")
            if identity is not None:
                if identity != (daemon.pid, uid):
                    message = (
                        "Private hotkey service owner differs from the confined daemon"
                    )
                    raise RuntimeError(message)
                return
            if self._monotonic() >= deadline:
                message = "Private hotkey service readiness timed out"
                raise RuntimeError(message)
            self._sleep(0.02)

    def _wait_path(
        self, path: Path, children: Sequence[subprocess.Popen[bytes]]
    ) -> None:
        deadline = self._monotonic() + 5
        while not path.exists():
            self.check(children)
            if self._monotonic() >= deadline:
                message = "Native session dependency readiness timed out"
                raise RuntimeError(message)
            self._sleep(0.02)

    def _final_keyboard(
        self,
        *,
        daemon_pin: OwnedProcess,
        daemon: subprocess.Popen[bytes],
        bus: subprocess.Popen[bytes],
        gid: int,
    ) -> Source:
        deadline = self._monotonic() + 5
        uinput = Path("/dev/uinput").stat().st_rdev
        while True:
            self.check([bus, daemon])
            for descriptor in Path(f"/proc/{daemon.pid}/fd").iterdir():
                try:
                    info = descriptor.stat()
                except FileNotFoundError:
                    continue
                if not stat.S_ISCHR(info.st_mode) or info.st_rdev != uinput:
                    continue
                number = int(descriptor.name)
                creator = daemon_pin.duplicate(number)
                try:
                    name = sysname(creator)
                except OSError as error:
                    os.close(creator)
                    if error.errno == errno.ENOENT:
                        continue
                    raise
                except BaseException:
                    os.close(creator)
                    raise
                source = Source(
                    process=daemon_pin,
                    creator=(number, creator),
                    name=name,
                    gid=gid,
                    publish_shortcuts=False,
                )
                if not source.final:
                    source.close()
                    message = "Stock hotkey daemon created a non-final device"
                    raise RuntimeError(message)
                return source
            if self._monotonic() >= deadline:
                message = "Stock final keyboard readiness timed out"
                raise RuntimeError(message)
            self._sleep(0.02)
