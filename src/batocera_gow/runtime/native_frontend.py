"""Run unchanged stock frontend and observe its owned inner native display.

Foreign-toplevel supplies app IDs and activation, not PIDs or a native/X11
backend discriminator. Live executable/ancestry credentials are therefore
recorded independently, never misrepresented as an authenticated PID/window join.
"""

import json
import math
import os
import re
import select
import signal
import socket
import stat
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from types import TracebackType
from typing import Self, TextIO
from xml.etree import ElementTree as ET

from .input_transport import OwnedProcess
from .native_diagnostics import (
    Desktop,
    DiagnosticError,
    application_credential,
    frontend_ready_flag,
    input_permitted,
    object_value,
    process_identity,
    publish_selected_log,
)
from .resolution_adapter import ProducerMode, load_producer_mode
from .resources import RUNTIME_ROOT, publish_bytes, publish_json
from .selection import ImageSelection, profile_selection
from .session_process import ProcessSupervisor, launch_process
from .session_timing import inspect_retroarch_timing

FRONTEND_READY = Path("/tmp/emulationstation.ready")  # noqa: S108 - unchanged stock flag inside the owned container's private /tmp.
INPUT_STATUS = Path("/run/gow-full-x86-input-transport.json")
MAX_STATUS_BYTES = 65536
MAX_MENU_LOG_BYTES = 16 * 1024 * 1024
PNG_HEADER_BYTES = 24
MAX_KEYBOARD_XML_BYTES = 2 * 1024 * 1024
USER_KEYBOARD = Path(
    "/home/retro/userdata/system/configs/emulationstation/es_input.cfg"
)
STOCK_KEYBOARD = Path("/usr/share/emulationstation/es_input.cfg")
NATIVE_SELECTION = profile_selection("batocera-v44-v3")

KEYBOARD_MAX_MESSAGE = 4096
KEYBOARD_MAX_RESPONSE = 4 * 65536
KEYBOARD_PHASES = ("idle", "down", "up", "withdraw", "abort")


def keyboard_control_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Decode the closed keyboard protocol without duplicate JSON properties."""
    value = dict(pairs)
    if len(value) != len(pairs):
        message = "Duplicate keyboard control property"
        raise DiagnosticError(message)
    return value


def parse_phase(data: bytes) -> str:
    """Accept one closed newline-delimited request, with no extra properties."""
    if (
        len(data) > KEYBOARD_MAX_MESSAGE
        or not data.endswith(b"\n")
        or data.count(b"\n") != 1
    ):
        message = "Invalid keyboard control framing"
        raise DiagnosticError(message)
    value = object_value(json.loads(data, object_pairs_hook=keyboard_control_pairs))
    phase = value.get("phase")
    if (
        set(value) != {"phase"}
        or not isinstance(phase, str)
        or phase not in KEYBOARD_PHASES
    ):
        message = "Invalid keyboard control phase"
        raise DiagnosticError(message)
    return phase


class KeyboardClient:
    """Borrow the closed phase API, never an event or creator descriptor.

    One connection owns the entire sequence. EOF, including exception unwinding,
    revokes the fixture. Abort is always allowed, independently of the lease.
    """

    def __init__(
        self,
        path: Path = Path("/run/gow-full-x86-native/keyboard.sock"),
        *,
        deadline: float | None = None,
    ) -> None:
        """Configure the original absolute observer deadline without connecting."""
        if deadline is not None and not math.isfinite(deadline):
            message = "Keyboard deadline must be finite"
            raise ValueError(message)
        self.path = path
        self.deadline = deadline
        self.connection: socket.socket | None = None

    def __enter__(self) -> Self:
        """Connect once to the root-owned, group-readable phase endpoint."""
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self._timeout())
            connection.connect(str(self.path))
            self.connection = connection
        except BaseException:
            connection.close()
            raise
        return self

    def _timeout(self, *, cleanup: bool = False) -> float:
        if cleanup or self.deadline is None:
            return 12
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            message = "Original keyboard observation deadline expired"
            raise TimeoutError(message)
        return min(12, remaining)

    def request(self, phase: str) -> dict[str, object]:
        """Request one literal phase and return the root receipt copied in reply."""
        request = (json.dumps({"phase": phase}) + "\n").encode()
        parse_phase(request)
        connection = self.connection
        if connection is None:
            message = "Keyboard client is not connected"
            raise DiagnosticError(message)
        connection.settimeout(self._timeout(cleanup=phase == "abort"))
        connection.sendall(request)
        response = bytearray()
        while not response.endswith(b"\n"):
            connection.settimeout(self._timeout(cleanup=phase == "abort"))
            block = connection.recv(
                min(KEYBOARD_MAX_MESSAGE, KEYBOARD_MAX_RESPONSE + 1 - len(response))
            )
            if not block or len(response) + len(block) > KEYBOARD_MAX_RESPONSE:
                message = "Keyboard root response absent or oversized"
                raise DiagnosticError(message)
            response.extend(block)
        value = object_value(json.loads(response))
        if value.get("schema") != 1 or value.get("error") is not None:
            message = "Keyboard root refused phase"
            raise DiagnosticError(message)
        self._timeout(cleanup=phase == "abort")
        return value

    def close(self) -> None:
        """Close the lease-owning connection without requiring a valid input lease."""
        if self.connection is not None:
            connection, self.connection = self.connection, None
            connection.close()

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Revoke control even when the caller's observation fails."""
        self.close()


def _keyboard_xml(path: Path) -> tuple[ET.Element, dict[str, object]]:
    """Read a bounded stable regular XML file without following its final link."""
    descriptor = os.open(
        path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_KEYBOARD_XML_BYTES:
            message = "Native keyboard XML is not a bounded regular file"
            raise DiagnosticError(message)
        data = stream.read(MAX_KEYBOARD_XML_BYTES + 1)
        after = os.fstat(stream.fileno())
        if (
            (
                before.st_dev,
                before.st_ino,
                before.st_mode,
                before.st_uid,
                before.st_gid,
                before.st_size,
                before.st_mtime_ns,
                before.st_ctime_ns,
            )
            != (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_uid,
                after.st_gid,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            )
            or (path.lstat().st_dev, path.lstat().st_ino)
            != (after.st_dev, after.st_ino)
            or len(data) > MAX_KEYBOARD_XML_BYTES
            or b"<!DOCTYPE" in data.upper()
            or b"<!ENTITY" in data.upper()
        ):
            message = "Native keyboard XML changed or contains unsupported declarations"
            raise DiagnosticError(message)
    try:
        root = ET.fromstring(data)  # noqa: S314 - bounded XML rejects DTD/entity declarations before parsing.
    except ET.ParseError as error:
        message = "Native keyboard XML is malformed"
        raise DiagnosticError(message) from error
    if root.tag != "inputList":
        message = "Native keyboard XML inputList is missing"
        raise DiagnosticError(message)
    return root, {
        "path": str(path),
        "identity": [
            after.st_dev,
            after.st_ino,
            after.st_uid,
            after.st_gid,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ],
    }


def inspect_keyboard_configuration(*, user: Path, stock: Path) -> dict[str, object]:
    """Pin effective exact Keyboard/-1 policy and require SPACE32 for start.

    Contextual stock loading tries an exact userdata match before the shared
    configuration. An ambiguous or non-exact keyboard block refuses rather than
    guessing an approximate match. No configuration is modified.
    """
    roots: list[tuple[str, ET.Element, dict[str, object]]] = []
    try:
        user_root, user_receipt = _keyboard_xml(user)
    except FileNotFoundError:
        user_receipt = {"path": str(user), "absent": True}
    else:
        roots.append(("userdata", user_root, user_receipt))
    stock_root, stock_receipt = _keyboard_xml(stock)
    roots.append(("stock", stock_root, stock_receipt))
    for label, root, receipt in roots:
        keyboard = [
            item
            for item in root.findall("inputConfig")
            if item.get("type") == "keyboard"
            or item.get("deviceGUID") == "-1"
            or item.get("deviceName") == "Keyboard"
        ]
        if not keyboard:
            continue
        if (
            len(keyboard) != 1
            or keyboard[0].get("type") != "keyboard"
            or keyboard[0].get("deviceGUID") != "-1"
            or keyboard[0].get("deviceName") != "Keyboard"
        ):
            message = "Native keyboard XML has ambiguous or approximate policy"
            raise DiagnosticError(message)
        bindings = [
            dict(item.attrib)
            for item in keyboard[0].findall("input")
            if item.get("name") == "start" or item.get("id") == "32"
        ]
        if bindings != [{"name": "start", "type": "key", "id": "32", "value": "1"}]:
            message = "Effective native keyboard start is not uniquely SPACE32"
            raise DiagnosticError(message)
        return {
            "selected": label,
            "configuration": receipt,
            "userdata": user_receipt,
            "stock": stock_receipt,
            "start": {"type": "key", "id": 32, "value": 1},
            "exact_es_source_revision": "unknown",
        }
    message = "Effective native keyboard SPACE32 start binding is missing"
    raise DiagnosticError(message)


class NativeFrontend(ProcessSupervisor):
    """Let the unchanged stock standalone script own its restart/display policy."""

    def run(self, env: Mapping[str, str]) -> int:
        """Own both stock frontend and its optional app-UID observation child."""
        self.install_signals()
        try:
            if env.get("GOW_NATIVE_RESULTS"):
                self.spawn(
                    [sys.executable, str(RUNTIME_ROOT / "native_frontend.py")], env
                )
            return self.run_child(["/usr/bin/emulationstation-standalone"], env)
        finally:
            self.close()


def confined_process(
    pid: int,
    *,
    uid: int,
    gid: int,
    ancestor: int,
    selection: ImageSelection = NATIVE_SELECTION,
) -> dict[str, object]:
    """Read live identity and ancestry under an immutable image's app contract.

    The native default stays strict even for an X11 consumer. Only the explicit
    legacy image selection admits a retained bounding ceiling, never grants.
    Actual capability operands remain in the receipt for later diagnosis.

    Raises:
        DiagnosticError: If credentials, ancestry or the process lifetime differ.
    """
    parent, start = process_identity(pid)
    fields = dict(
        line.split(":", 1)
        for line in Path(f"/proc/{pid}/status").read_text().splitlines()
        if ":" in line
    )
    application_credential(
        fields=fields,
        pid=pid,
        uid=uid,
        gid=gid,
        selection=(
            "legacy-approved"
            if selection.display_backend == "xwayland-openbox"
            else "native-live"
        ),
    )
    visited = {pid}
    current = parent
    while current != ancestor:
        if current <= 1 or current in visited:
            message = "Native frontend is outside the owned compositor ancestry"
            raise DiagnosticError(message)
        visited.add(current)
        current, _ = process_identity(current)
    if process_identity(pid) != (parent, start):
        message = "Native frontend identity changed during inspection"
        raise DiagnosticError(message)
    return {
        "pid": pid,
        "parent": parent,
        "start": start,
        "uid": uid,
        "gid": gid,
        "groups": [int(value) for value in fields.get("Groups", "").split()],
        "capabilities": {
            key: fields.get(key, "").strip()
            for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs")
        },
        "capability_free": True,
        "no_new_privileges": True,
        "ancestor": ancestor,
    }


def native_status(path: Path) -> dict[str, object] | None:
    """Require root-owned final evdev admission and configured native parent routes.

    Route names describe configuration, not observed parent-client delivery.
    """
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(descriptor, encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > MAX_STATUS_BYTES
        ):
            message = "Unsafe native input admission status"
            raise DiagnosticError(message)
        status = object_value(json.load(stream))
    if status.get("error"):
        message = "Native input admission failed"
        raise DiagnosticError(message)
    if status.get("ready") is not True:
        return None
    sources = status.get("sources")
    if (
        status.get("display_backend") != "stock-labwc"
        or status.get("route") != "stock-final-keyboard-to-LabWC-libinput"
        or any(
            status.get(key) != "native-parent-seat-to-LabWC-wayland"
            for key in ("parent_keyboard_route", "parent_pointer_route")
        )
        or not isinstance(sources, list)
        or len(sources) != 1
    ):
        message = "Native final evdev or parent-seat route is not stock LabWC"
        raise DiagnosticError(message)
    final = object_value(sources[0])
    if final.get("role") != "final" or final.get("name") != "batocera hotkeys":
        message = "Native final keyboard identity is missing"
        raise DiagnosticError(message)
    for value in (status.get("compositor_pid"), final.get("source_pid")):
        if type(value) is not int or value <= 1:
            message = "Native display/input process identity is absent"
            raise DiagnosticError(message)
    if not isinstance(status.get("input_fds"), list) or not status["input_fds"]:
        message = "Native final keyboard FD admission is absent"
        raise DiagnosticError(message)
    return status


def _frontend_capture_remaining(deadline: float | None) -> float:
    if deadline is None:
        return math.inf
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        message = "Native frontend capture deadline expired"
        raise DiagnosticError(message)
    return remaining


def active_frontend(*, deadline: float | None = None) -> bool:
    """Require actual matching list output, not wlrctl's potentially masked zero."""
    result = subprocess.run(
        [
            "/usr/bin/wlrctl",
            "toplevel",
            "list",
            "app_id:emulationstation",
            "state:active",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=min(5, _frontend_capture_remaining(deadline)),
    )
    lines = result.stdout.splitlines()
    return (
        result.returncode == 0
        and not result.stderr
        and len(lines) == 1
        and lines[0].startswith("emulationstation: ")
    )


def capture_native(
    path: Path, mode: ProducerMode, *, deadline: float | None = None
) -> dict[str, object]:
    """Capture matching output geometry within the caller's deadline if provided."""
    data, receipt = _read_native_capture(path=path, mode=mode, deadline=deadline)
    publish_bytes(path, data)
    return receipt


def _read_native_capture(
    path: Path, mode: ProducerMode, *, deadline: float | None
) -> tuple[bytes, dict[str, object]]:
    """Get the original grim bytes and geometry without publishing evidence."""
    query = subprocess.run(
        ["/usr/bin/wlr-randr", "--json"],
        check=True,
        capture_output=True,
        text=True,
        timeout=min(5, _frontend_capture_remaining(deadline)),
    )
    raw: object = json.loads(query.stdout)
    if not isinstance(raw, list):
        message = "Native output query is not an array"
        raise DiagnosticError(message)
    outputs = [object_value(item) for item in raw]
    enabled = [output for output in outputs if output.get("enabled") is True]
    if len(enabled) != 1 or not isinstance(enabled[0].get("name"), str):
        message = "Expected one actual native output"
        raise DiagnosticError(message)
    output = enabled[0]
    modes = output.get("modes")
    if not isinstance(modes, list):
        message = "Native output modes are absent"
        raise DiagnosticError(message)
    current = [
        object_value(item)
        for item in modes
        if object_value(item).get("current") is True
    ]
    if len(current) != 1 or (current[0].get("width"), current[0].get("height")) != (
        mode.width,
        mode.height,
    ):
        message = "Native output differs from immutable producer geometry"
        raise DiagnosticError(message)
    screenshot = subprocess.run(  # noqa: S603 - stock grim with a validated real output name as one argv element.
        ["/usr/bin/grim", "-o", str(output["name"]), "-"],
        check=True,
        capture_output=True,
        timeout=min(10, _frontend_capture_remaining(deadline)),
    )
    data = screenshot.stdout
    if (
        len(data) < PNG_HEADER_BYTES
        or data[:8] != b"\x89PNG\r\n\x1a\n"
        or data[12:16] != b"IHDR"
        or struct.unpack("!II", data[16:24]) != (mode.width, mode.height)
    ):
        message = "Native screenshot has incorrect PNG geometry"
        raise DiagnosticError(message)
    _frontend_capture_remaining(deadline)
    return data, {
        "path": path.name,
        "width": mode.width,
        "height": mode.height,
        "output": output["name"],
        "mechanism": "stock grim/wlr-screencopy",
        "visual_review": "pending",
        "producer_refresh": mode.refresh,
        "native_refresh": current[0].get("refresh"),
    }


def find_frontend_identity(compositor: int) -> dict[str, object]:
    """Find one actual executable within the owned compositor's app ancestry."""
    candidates: list[dict[str, object]] = []
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            executable = (proc / "exe").resolve().name
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            # Unrelated root/nondumpable actors are intentionally not inspectable.
            # A matched frontend's credential/ancestry failures remain fatal below.
            continue
        if executable != "emulationstation":
            continue
        try:
            candidates.append(
                confined_process(
                    int(proc.name),
                    uid=os.getuid(),
                    gid=os.getgid(),
                    ancestor=compositor,
                )
            )
        except (FileNotFoundError, ProcessLookupError):
            continue
    if len(candidates) != 1:
        message = "Expected exactly one live owned native frontend executable"
        raise DiagnosticError(message)
    return candidates[0]


def _frontend_compositor(status: dict[str, object]) -> int:
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native compositor identity is absent"
        raise DiagnosticError(message)
    return compositor


def _frontend_candidate(identity: dict[str, object], flag: object) -> dict[str, object]:
    """Record the stock candidate without claiming a visible menu."""
    return {
        **identity,
        "executable": "emulationstation",
        "initialization_candidate": True,
        "visual_review": "pending",
        "ready_flag_identity": flag,
        "active_app_id": "emulationstation",
        "pid_window_join": "not provided by foreign-toplevel protocol",
    }


def _frontend_checkpoint(
    *,
    capture_path: Path,
    mode: ProducerMode,
    status: dict[str, object],
    frontend: dict[str, object],
    deadline: float,
) -> dict[str, object]:
    """Require the original live identities and activation around one capture."""
    _frontend_capture_remaining(deadline)
    compositor = _frontend_compositor(status)
    identity = find_frontend_identity(compositor)
    flag = frontend["ready_flag_identity"]
    if _frontend_candidate(identity, flag) != frontend:
        message = "Native frontend identity differs from original candidate"
        raise DiagnosticError(message)
    pid, sources = identity["pid"], status["sources"]
    if not isinstance(sources, list):
        message = "Native final source list is absent"
        raise DiagnosticError(message)
    final_pid = object_value(sources[0]).get("source_pid")
    if not isinstance(pid, int) or not isinstance(final_pid, int):
        message = "Native frontend/final process identity is absent"
        raise DiagnosticError(message)
    with ExitStack() as pins:
        handles: list[int] = []
        for value in (pid, compositor, final_pid):
            handle = os.pidfd_open(value)
            pins.callback(os.close, handle)
            handles.append(handle)
        if (
            status.get("app_uid") != os.getuid()
            or status.get("app_gid") != os.getgid()
            or process_identity(compositor)[1] != status.get("compositor_start")
            or process_identity(final_pid)[1] != status.get("final_source_start")
        ):
            message = "Native input/compositor start or app identity differs"
            raise DiagnosticError(message)

        def check() -> None:
            input_permitted()
            if (
                select.select(handles, [], [], 0)[0]
                or not active_frontend(deadline=deadline)
                or frontend_ready_flag(FRONTEND_READY, os.getuid()) != flag
                or native_status(INPUT_STATUS) != status
                or confined_process(
                    pid,
                    uid=os.getuid(),
                    gid=os.getgid(),
                    ancestor=compositor,
                )
                != identity
            ):
                message = "Native frontend/input identity changed during capture"
                raise DiagnosticError(message)
            _frontend_capture_remaining(deadline)

        check()
        capture = capture_native(path=capture_path, mode=mode, deadline=deadline)
        check()
    return capture


def _wait_frontend_activation(
    deadline: float,
    status: dict[str, object],
    flag: list[int],
    frontend: dict[str, object],
) -> None:
    """Wait for actual ES activation after menu exit within the original deadline."""
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native compositor identity is absent"
        raise DiagnosticError(message)
    while time.monotonic() < deadline:
        input_permitted()
        if (
            native_status(INPUT_STATUS) != status
            or frontend_ready_flag(FRONTEND_READY, os.getuid()) != flag
        ):
            message = "Native frontend/input identity changed during capture"
            raise DiagnosticError(message)
        identity = find_frontend_identity(compositor)
        if any(frontend.get(key) != value for key, value in identity.items()):
            message = "Native frontend identity differs from original candidate"
            raise DiagnosticError(message)
        active = active_frontend()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if active:
            return
        time.sleep(min(0.05, remaining))
    message = "Native frontend return activation deadline expired"
    raise DiagnosticError(message)


def _active_menu(*, deadline: float | None = None) -> str | None:
    """Observe an active stock menu title without inventing a PID/window join."""
    result = subprocess.run(
        ["/usr/bin/wlrctl", "toplevel", "list", "state:active"],
        check=False,
        capture_output=True,
        text=True,
        timeout=min(5, _frontend_capture_remaining(deadline)),
    )
    lines = result.stdout.splitlines()
    if (
        result.returncode
        or result.stderr
        or len(lines) != 1
        or lines[0].partition(": ")[2] != "RetroArch"
    ):
        return None
    return lines[0]


def _wait_menu(
    child: subprocess.Popen[bytes], log: Path, context: str, deadline: float
) -> str:
    """Require the actual selected GL context, NVIDIA renderer and active menu."""
    while time.monotonic() < deadline:
        input_permitted()
        if child.poll() is not None:
            message = "Stock menu exited before its display checkpoint"
            raise DiagnosticError(message)
        output = log.read_text(encoding="utf-8", errors="replace")
        active = _active_menu(deadline=deadline if context == "wayland" else None)
        if (
            re.findall(r'\[GL\] Found GL context: "([^"]+)"', output) == [context]
            and "[GL] Vendor: NVIDIA Corporation, Renderer: " in output
            and active is not None
        ):
            return active
        time.sleep(min(0.05, max(0, deadline - time.monotonic())))
    message = "Stock menu context/rendering readiness deadline expired"
    raise DiagnosticError(message)


def _menu_timing(command: list[str], mode: ProducerMode) -> dict[str, object]:
    """Report the selected diagnostic stack, never an in-memory/default claim."""
    inspection = inspect_retroarch_timing(
        argv=command,
        producer_refresh=mode.refresh,
        generated_config=Path("/userdata/system/configs/retroarch/retroarchcustom.cfg"),
        resolved_configfile="/etc/retroarch.cfg",
        cwd=Path.cwd(),
    )
    return {
        "route": "owned NoCore explicit diagnostic, not generated game config",
        "producer_refresh": inspection.producer_refresh,
        "configured_refresh": (
            str(inspection.configured_refresh)
            if inspection.configured_refresh is not None
            else None
        ),
        "config_files": [str(path) for path in inspection.config_files],
        "problems": list(inspection.problems),
        "selected_stack_agrees": inspection.agrees,
        "final_in_memory_timing": "not inspected",
    }


@contextmanager
def _menu_log(path: Path, owner: ProcessSupervisor) -> Iterator[tuple[Path, TextIO]]:
    """Keep live output private; publish only after owned writers have closed."""
    if os.path.lexists(path):
        raise FileExistsError(path)
    working = path.with_name(path.name + ".working")
    descriptor = os.open(
        working, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600
    )
    created = os.fstat(descriptor)
    try:
        with ExitStack() as resources:
            output = resources.enter_context(
                os.fdopen(descriptor, "w", encoding="utf-8")
            )
            reader = os.open(working, os.O_RDONLY | os.O_NOFOLLOW)
            resources.callback(os.close, reader)
            observed = os.fstat(reader)
            if (observed.st_dev, observed.st_ino) != (created.st_dev, created.st_ino):
                message = "Native consumer working log identity changed"
                raise DiagnosticError(message)
            try:
                yield working, output
            finally:
                try:
                    owner.close()
                finally:
                    output.close()
                data = os.pread(reader, MAX_MENU_LOG_BYTES + 1, 0)
                if len(data) > MAX_MENU_LOG_BYTES:
                    message = "Native consumer log exceeds the evidence limit"
                    raise DiagnosticError(message)
                publish_bytes(path, data)
    finally:
        try:
            current = working.lstat()
        except FileNotFoundError:
            pass
        else:
            if (current.st_dev, current.st_ino) != (created.st_dev, created.st_ino):
                message = "Native consumer working log identity changed"
                raise DiagnosticError(message)
            working.unlink()


def _wait_x11_menu(
    *, desktop: Desktop, process: OwnedProcess, deadline: float
) -> dict[str, object]:
    """Require a real focused X11 window before the original observer deadline."""
    while time.monotonic() < deadline:
        input_permitted()
        window = desktop.menu_window(process)
        if window is not None:
            return window
        if not process.valid():
            message = "Native X11 consumer exited before window observation"
            raise DiagnosticError(message)
        time.sleep(min(0.05, max(0, deadline - time.monotonic())))
    message = "Native X11 consumer active window deadline expired"
    raise DiagnosticError(message)


@dataclass(frozen=True)
class _MenuObservation:
    """Retain the selected protocol and activation within the original deadline."""

    protocol: str
    active: str
    deadline: float


def _flat_menu_entries(data: bytes) -> bool:
    """Detect only a solid interior of the stock NoCore Ozone entry pane."""
    # Use stock Pillow only when this diagnostic actually samples the menu.
    from PIL import Image  # noqa: PLC0415

    with BytesIO(data) as stream, Image.open(stream, formats=("PNG",)) as frame:
        width, height = frame.size
        # Stay inside the right-hand list, below its first highlight and
        # away from sidebars, header and footer at the supported producer modes.
        with frame.crop(
            (3 * width // 8, height // 4, 7 * width // 8, 3 * height // 4)
        ) as pane:
            return len(pane.getcolors(maxcolors=1) or ()) == 1


def _capture_wayland_menu(
    *,
    path: Path,
    mode: ProducerMode,
    deadline: float,
    check: Callable[[], None],
) -> dict[str, object]:
    """Publish the first frame without the known blank pane, pending review."""
    first_flat = None
    try:
        while time.monotonic() < deadline:
            check()
            data, receipt = _read_native_capture(
                path=path, mode=mode, deadline=deadline
            )
            flat = _flat_menu_entries(data)
            check()
            if not flat:
                publish_bytes(path, data)
                return receipt
            if first_flat is None:
                first_flat = data
            time.sleep(min(0.05, max(0, deadline - time.monotonic())))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failure = error
    else:
        failure = DiagnosticError(
            "Stock Wayland menu entry pane stayed flat until deadline"
            if first_flat is not None
            else "Stock Wayland menu capture deadline expired"
        )
    if first_flat is not None:
        try:
            publish_bytes(path.with_name("frontend-failure.png"), first_flat)
        except OSError as evidence_error:
            failure.add_note(
                "Retaining rejected Wayland frame failed: "
                f"{type(evidence_error).__name__} (errno {evidence_error.errno})"
            )
    raise failure


def _capture_menu(
    *,
    child: subprocess.Popen[bytes],
    status: dict[str, object],
    observation: _MenuObservation,
    path: Path,
    mode: ProducerMode,
) -> tuple[dict[str, object], dict[str, object], dict[str, object] | None]:
    """Keep consumer/listener lifetimes and real focus stable across inner capture."""
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native consumer compositor identity is absent"
        raise DiagnosticError(message)
    identity = confined_process(
        pid=child.pid, uid=os.getuid(), gid=os.getgid(), ancestor=compositor
    )
    if Path(f"/proc/{child.pid}/exe").resolve() != Path("/usr/bin/retroarch").resolve():
        message = "Native consumer executable differs from stock RetroArch"
        raise DiagnosticError(message)
    with ExitStack() as pins:
        process = OwnedProcess(child.pid)
        pins.callback(process.close)
        if process.start != identity["start"]:
            message = "Native consumer process lifetime changed"
            raise DiagnosticError(message)
        desktop = None
        window = None
        if observation.protocol == "x11":
            compositor_process = OwnedProcess(compositor)
            pins.callback(compositor_process.close)
            if compositor_process.start != status.get("compositor_start"):
                message = "Native X11 listener compositor lifetime changed"
                raise DiagnosticError(message)
            desktop = Desktop(native_compositor=compositor_process)
            pins.callback(desktop.close)
            window = _wait_x11_menu(
                desktop=desktop, process=process, deadline=observation.deadline
            )

        def check() -> None:
            input_permitted()
            if (
                time.monotonic() >= observation.deadline
                or not process.valid()
                or child.poll() is not None
                or _active_menu(
                    deadline=observation.deadline
                    if observation.protocol == "wayland"
                    else None
                )
                != observation.active
                or native_status(INPUT_STATUS) != status
                or Path(f"/proc/{child.pid}/exe").resolve()
                != Path("/usr/bin/retroarch").resolve()
                or confined_process(
                    pid=child.pid, uid=os.getuid(), gid=os.getgid(), ancestor=compositor
                )
                != identity
                or (desktop is not None and desktop.menu_window(process) != window)
            ):
                message = "Native consumer identity/display changed during capture"
                raise DiagnosticError(message)
            if observation.protocol == "wayland":
                _frontend_capture_remaining(observation.deadline)

        if observation.protocol == "wayland":
            capture = _capture_wayland_menu(
                path=path, mode=mode, deadline=observation.deadline, check=check
            )
        else:
            check()
            capture = capture_native(path, mode)
            check()
    return identity, capture, window


def probe_menu(
    directory: Path,
    mode: ProducerMode,
    status: dict[str, object],
    protocol: str,
    deadline: float,
) -> tuple[dict[str, object], dict[str, object]]:
    """Render an unchanged NoCore menu; terminate only its owned diagnostic group.

    This bypasses game generation intentionally. It is not ticket05 launcher,
    input, gameplay or native-exit qualification, and supplies no timing default.
    """
    if protocol not in ("wayland", "x11"):
        message = "Unsupported stock display diagnostic protocol"
        raise ValueError(message)
    context = "gl_sdl" if protocol == "x11" else "wayland"
    name = "retroarch-" + protocol
    config = directory / (name + ".cfg")
    publish_bytes(
        config,
        (
            'video_driver = "gl"\n'
            f'video_context_driver = "{context}"\n'
            'assets_directory = "/usr/share/libretro/assets"\n'
            'video_font_path = "/usr/share/fonts/dejavu/DejaVuSansMono.ttf"\n'
            'video_fullscreen = "true"\n'
            f'video_fullscreen_x = "{mode.width}"\n'
            f'video_fullscreen_y = "{mode.height}"\n'
            'config_save_on_exit = "false"\n'
        ).encode(),
    )
    command = [
        "/usr/bin/retroarch",
        "--menu",
        "--verbose",
        "--config",
        "/etc/retroarch.cfg",
        "--appendconfig",
        str(config),
    ]
    owner = ProcessSupervisor(launch_process, time.monotonic, time.sleep)
    environment = dict(os.environ)
    if protocol == "x11":
        environment["SDL_VIDEODRIVER"] = "x11"
    log = directory / (name + ".log")
    with _menu_log(log, owner) as (working, output):
        child = owner.spawn(
            command=command, env=environment, stdout=output, stderr=subprocess.STDOUT
        )
        active = _wait_menu(
            child=child, log=working, context=context, deadline=deadline
        )
        identity, capture, window = _capture_menu(
            child=child,
            status=status,
            observation=_MenuObservation(
                protocol=protocol, active=active, deadline=deadline
            ),
            path=directory / (name + ".png"),
            mode=mode,
        )
    return {
        "status": "passed",
        "name": name,
        "display_protocol": protocol,
        "process": identity,
        "executable": "/usr/bin/retroarch",
        "argv": command,
        "observed_gl_context": context,
        "active_toplevel": active,
        "pid_window_join": (
            "authenticated-X11-window"
            if protocol == "x11"
            else "not provided by foreign-toplevel protocol"
        ),
        "x11_window": window,
        "log": log.name,
        "capture": capture["path"],
        "timing": _menu_timing(command, mode),
        "cleanup": {
            "owned_group_terminated": True,
            "returncode": child.returncode,
            "natural_game_exit": "not tested",
        },
    }, capture


def _keyboard_checkpoint(
    checkpoint: dict[str, object],
) -> tuple[dict[str, object], dict[str, object], list[int], int]:
    """Reuse the pinned returned frontend and reject a replaced current flag."""
    status = object_value(checkpoint["transport"])
    frontend = object_value(checkpoint["frontend"])
    flag = frontend_ready_flag(FRONTEND_READY, os.getuid())
    if flag is None or frontend.get("ready_flag_identity") != flag:
        message = "Native keyboard original frontend flag changed"
        raise DiagnosticError(message)
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native compositor identity is absent"
        raise DiagnosticError(message)
    return status, frontend, flag, compositor


def probe_keyboard(
    *,
    directory: Path,
    mode: ProducerMode,
    checkpoint: dict[str, object],
    deadline: float,
    captures: list[dict[str, object]],
) -> dict[str, object]:
    """Capture one raw MENU-to-stock-SPACE challenge, never a shortcut UI pass.

    Sampling does not decide whether a menu was visible. Immutable snapshots
    remain pending until the coordinator reviews no MAIN MENU to MAIN MENU.
    """
    status, frontend, flag, compositor = _keyboard_checkpoint(checkpoint)
    configuration = inspect_keyboard_configuration(
        user=USER_KEYBOARD, stock=STOCK_KEYBOARD
    )

    def check() -> None:
        input_permitted()
        if time.monotonic() >= deadline:
            message = "Native raw keyboard observation deadline expired"
            raise DiagnosticError(message)
        if (
            native_status(INPUT_STATUS) != status
            or frontend_ready_flag(FRONTEND_READY, os.getuid()) != flag
            or not active_frontend()
            or inspect_keyboard_configuration(user=USER_KEYBOARD, stock=STOCK_KEYBOARD)
            != configuration
        ):
            message = (
                "Native raw keyboard focus, configuration or input identity changed"
            )
            raise DiagnosticError(message)
        identity = find_frontend_identity(compositor)
        if any(frontend.get(key) != value for key, value in identity.items()):
            message = "Native frontend identity differs from original candidate"
            raise DiagnosticError(message)

    check()
    before = _frontend_checkpoint(
        capture_path=directory / "frontend-keyboard-before.png",
        mode=mode,
        status=status,
        frontend=frontend,
        deadline=deadline,
    )
    before["captured_monotonic_ns"] = time.monotonic_ns()
    captures.append(before)
    phases: list[dict[str, object]] = []
    after: list[dict[str, object]] = []
    with KeyboardClient(deadline=deadline) as client:
        try:
            for phase in ("idle", "down", "up"):
                check()
                phases.append(client.request(phase))
                check()
            for index in (1, 2):
                capture = _frontend_checkpoint(
                    capture_path=directory / f"frontend-keyboard-after-{index}.png",
                    mode=mode,
                    status=status,
                    frontend=frontend,
                    deadline=deadline,
                )
                capture["captured_monotonic_ns"] = time.monotonic_ns()
                captures.append(capture)
                after.append(capture)
                check()
            phases.append(client.request("withdraw"))
        finally:
            # This cleanup must remain callable after lease/focus/deadline loss.
            if not phases or phases[-1].get("phase") != "withdrawn":
                client.request("abort")
    return {
        "status": "observed",
        "visual_review": "pending",
        "shortcut_transition": "pending-visual-review",
        "expected_transition": "no MAIN MENU to MAIN MENU",
        "configuration": configuration,
        "before": before,
        "after": after,
        "phases": phases,
        "scope": (
            "one raw KEY_MENU down/up, not Guide/controller or gameplay acceptance"
        ),
    }


def observe_frontend(directory: Path, timeout: float) -> int:
    """Correlate stock readyflag, app ancestry, active app-ID and real capture."""
    if os.getuid() <= 0 or timeout <= 0 or not math.isfinite(timeout):
        message = "Native observer requires non-root and finite timeout"
        raise DiagnosticError(message)
    mode = load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
    publish_json(
        directory / "startup.json",
        {
            "uid": os.getuid(),
            "gid": os.getgid(),
            "mode": "normal-native-frontend-observer",
        },
    )
    result: dict[str, object] = {
        "schema": 1,
        "status": "failed",
        "captures": [],
        "errors": [],
    }
    deadline = time.monotonic() + timeout
    try:
        armed = False
        while time.monotonic() < deadline:
            try:
                input_permitted()
                armed = True
            except InterruptedError:
                if armed:
                    raise
                time.sleep(0.05)
                continue
            status = native_status(INPUT_STATUS)
            flag = frontend_ready_flag(FRONTEND_READY, os.getuid())
            if (
                status is not None
                and flag is not None
                and active_frontend(deadline=deadline)
            ):
                frontend = _frontend_candidate(
                    find_frontend_identity(_frontend_compositor(status)), flag
                )
                if os.environ.get("GOW_INTEGRATION_CASE", "").startswith("frontend/"):
                    result.update(frontend=frontend, transport=status)
                    # Integration-only import avoids pulling device-free setup
                    # back into production runtime's import/initialization cycle.
                    from .resolution_contract import collect_resolution_contract  # noqa: PLC0415 - integration-only import avoids the startup cycle.

                    result["resolution_contract"] = collect_resolution_contract(
                        selection=NATIVE_SELECTION,
                        directory=directory,
                        deadline=deadline,
                    )
                # The first required image comes after resolution preparation,
                # before input or NoCore. Only visual review can admit a menu.
                captures = [
                    _frontend_checkpoint(
                        capture_path=directory / "frontend-ready.png",
                        mode=mode,
                        status=status,
                        frontend=frontend,
                        deadline=deadline,
                    ),
                ]
                consumers: list[dict[str, object]] = []
                result.update(
                    frontend=frontend,
                    transport=status,
                    consumers=consumers,
                    captures=captures,
                )
                if os.environ.get("GOW_NATIVE_KEYBOARD") == "key-menu-once":
                    result["keyboard_source"] = probe_keyboard(
                        directory=directory,
                        mode=mode,
                        checkpoint=result,
                        deadline=deadline,
                        captures=captures,
                    )
                for protocol in ("wayland", "x11"):
                    consumer, capture = probe_menu(
                        directory=directory,
                        mode=mode,
                        status=status,
                        protocol=protocol,
                        deadline=deadline,
                    )
                    consumers.append(consumer)
                    captures.append(capture)
                _wait_frontend_activation(
                    deadline=deadline,
                    status=status,
                    flag=flag,
                    frontend=frontend,
                )
                capture = _frontend_checkpoint(
                    capture_path=directory / "frontend-returned.png",
                    mode=mode,
                    status=status,
                    frontend=frontend,
                    deadline=deadline,
                )
                captures.append(capture)
                result.update(status="passed", returned_frontend=frontend)
                break
            time.sleep(0.05)
        else:
            message = "Normal native frontend readiness deadline expired"
            raise DiagnosticError(message)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        result["status"] = "failed"
        result["errors"] = [
            str(error) if isinstance(error, DiagnosticError) else type(error).__name__,
            *getattr(error, "__notes__", []),
        ]
    selected_errors = result["errors"]
    lines = (
        [str(value) for value in selected_errors]
        if isinstance(selected_errors, list)
        else []
    )
    publish_selected_log(
        directory,
        [
            "normal native frontend observation: " + str(result["status"]),
            *lines,
        ],
    )
    publish_json(directory / "frontend-probe.json", result)
    return 0 if result["status"] == "passed" else 1


def main() -> int:
    """Run only the normal frontend's explicitly enabled owned observation."""

    def interrupted(signum: int, _frame: object) -> None:
        raise InterruptedError(signum)

    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
        signal.signal(signum, interrupted)
    timeout = float(os.environ["GOW_NATIVE_FRONTEND_TIMEOUT"])
    signal.alarm(int(timeout) + 20)
    try:
        return observe_frontend(Path(os.environ["GOW_NATIVE_RESULTS"]), timeout)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    raise SystemExit(main())
