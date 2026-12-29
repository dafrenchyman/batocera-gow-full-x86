"""Own stock NoCore menu children, display observation and settled private logs."""

import os
import re
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import TextIO

from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.session_timing import inspect_retroarch_timing
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.resources import publish_bytes
from batocera_gow.runtime.session.process import ProcessSupervisor, launch_process

from . import identity as identities
from . import native_capture

MAX_MENU_LOG_BYTES = 16 * 1024 * 1024


def active_menu(*, deadline: float | None = None) -> str | None:
    """Observe an active stock menu title without inventing a PID/window join."""
    result = subprocess.run(
        ["/usr/bin/wlrctl", "toplevel", "list", "state:active"],
        check=False,
        capture_output=True,
        text=True,
        timeout=min(5, native_capture.frontend_capture_remaining(deadline)),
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


def wait_menu(
    child: subprocess.Popen[bytes], log: Path, context: str, deadline: float
) -> str:
    """Require the actual selected GL context, NVIDIA renderer and active menu."""
    while time.monotonic() < deadline:
        input_permitted()
        if child.poll() is not None:
            message = "Stock menu exited before its display checkpoint"
            raise DiagnosticError(message)
        output = log.read_text(encoding="utf-8", errors="replace")
        active = active_menu(deadline=deadline if context == "wayland" else None)
        if (
            re.findall(r'\[GL\] Found GL context: "([^"]+)"', output) == [context]
            and "[GL] Vendor: NVIDIA Corporation, Renderer: " in output
            and active is not None
        ):
            return active
        time.sleep(min(0.05, max(0, deadline - time.monotonic())))
    message = "Stock menu context/rendering readiness deadline expired"
    raise DiagnosticError(message)


def menu_timing(command: list[str], mode: ProducerMode) -> dict[str, object]:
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
def menu_log(path: Path, owner: ProcessSupervisor) -> Iterator[tuple[Path, TextIO]]:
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


def wait_x11_menu(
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
class MenuObservation:
    """Retain the selected protocol and activation within the original deadline."""

    protocol: str
    active: str
    deadline: float


def flat_menu_entries(data: bytes) -> bool:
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


def capture_wayland_menu(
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
            data, receipt = native_capture.read_native_capture(
                path=path, mode=mode, deadline=deadline
            )
            flat = flat_menu_entries(data)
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


def capture_menu(
    *,
    child: subprocess.Popen[bytes],
    status: dict[str, object],
    observation: MenuObservation,
    path: Path,
    mode: ProducerMode,
) -> tuple[dict[str, object], dict[str, object], dict[str, object] | None]:
    """Keep consumer/listener lifetimes and real focus stable across inner capture."""
    compositor = status["compositor_pid"]
    if not isinstance(compositor, int):
        message = "Native consumer compositor identity is absent"
        raise DiagnosticError(message)
    identity = identities.confined_process(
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
            window = wait_x11_menu(
                desktop=desktop, process=process, deadline=observation.deadline
            )

        def check() -> None:
            input_permitted()
            if (
                time.monotonic() >= observation.deadline
                or not process.valid()
                or child.poll() is not None
                or active_menu(
                    deadline=observation.deadline
                    if observation.protocol == "wayland"
                    else None
                )
                != observation.active
                or identities.native_status(identities.INPUT_STATUS) != status
                or Path(f"/proc/{child.pid}/exe").resolve()
                != Path("/usr/bin/retroarch").resolve()
                or identities.confined_process(
                    pid=child.pid, uid=os.getuid(), gid=os.getgid(), ancestor=compositor
                )
                != identity
                or (desktop is not None and desktop.menu_window(process) != window)
            ):
                message = "Native consumer identity/display changed during capture"
                raise DiagnosticError(message)
            if observation.protocol == "wayland":
                native_capture.frontend_capture_remaining(observation.deadline)

        if observation.protocol == "wayland":
            capture = capture_wayland_menu(
                path=path, mode=mode, deadline=observation.deadline, check=check
            )
        else:
            check()
            capture = native_capture.capture_native(path, mode)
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
    with menu_log(log, owner) as (working, output):
        child = owner.spawn(
            command=command, env=environment, stdout=output, stderr=subprocess.STDOUT
        )
        active = wait_menu(child=child, log=working, context=context, deadline=deadline)
        identity, capture, window = capture_menu(
            child=child,
            status=status,
            observation=MenuObservation(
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
        "timing": menu_timing(command, mode),
        "cleanup": {
            "owned_group_terminated": True,
            "returncode": child.returncode,
            "natural_game_exit": "not tested",
        },
    }, capture
