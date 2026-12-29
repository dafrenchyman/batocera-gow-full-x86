"""Own one stock LabWC session, its dependencies, admission and teardown."""

import errno
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from batocera_gow.runtime.input.bus import bus_connection_identity
from batocera_gow.runtime.input.hook import install_hook
from batocera_gow.runtime.input.inspection import (
    native_keyboard_inspection,
    prepare_keyboard_inspection,
    stock_shortcut_inspection,
)
from batocera_gow.runtime.input.packets import write_status
from batocera_gow.runtime.input.process_pins import OwnedProcess, live, process_stat
from batocera_gow.runtime.input.requests import TRANSPORT_MODE
from batocera_gow.runtime.input.shortcut.grant import prepare_shortcut_directory
from batocera_gow.runtime.input.shortcut.service import StockShortcutService
from batocera_gow.runtime.input.sources import Source, final_input_descriptors, sysname
from batocera_gow.runtime.input.udev_home import WolfUdevHome
from batocera_gow.runtime.integration_cases import native_session_command
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session.labwc_environment import prepare_native_environment
from batocera_gow.runtime.session.labwc_processes import (
    DISPLAY_SHUTDOWN_GRACE,
    owned_compositor_live,
    pin_primary,
    settle_compositor,
    start_display,
    wait_for_compositor_exit,
)
from batocera_gow.runtime.session.labwc_services import (
    prepare_private_udev_directory,
    privilege_command,
    stock_privilege_invocation,
    system_bus_configuration,
)
from batocera_gow.runtime.session.process import ProcessSupervisor

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.input.keyboard.diagnostic import (
        KeyboardDiagnostic,
    )


def _final_keyboard_valid(source: Source, *, keyboard_diagnostic: bool) -> bool:
    with stock_shortcut_inspection():
        if keyboard_diagnostic:
            with native_keyboard_inspection():
                return source.valid()
        return source.valid()


class NativeSession(ProcessSupervisor):
    """Keep privileged input setup separate from unprivileged stock display actors."""

    _keyboard: "KeyboardDiagnostic | None" = None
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
        compositor, compositor_pin, log = start_display(
            supervisor=self,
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
                primary = pin_primary(compositor_pin, command=command, uid=uid)
                if primary is not None:
                    resources.callback(primary.close)
            if primary is not None and not primary.valid():
                # Procfs can enter zombie/empty-argv teardown before pidfd
                # readiness. Stop dispatch now, but accept normal completion
                # only after the original primary and compositor really end.
                status = settle_compositor(compositor, compositor_pin)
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
                    status = settle_compositor(compositor, compositor_pin)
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
                    # Assemble the observer only after the exact opt-in is admitted.
                    from batocera_gow.runtime.diagnostics.input.keyboard import (  # noqa: PLC0415 - assemble only after exact opt-in.
                        diagnostic as keyboard_diagnostic,
                    )

                    self._keyboard = keyboard_diagnostic.KeyboardDiagnostic(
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
                                "batocera_gow.runtime.diagnostics.input.keyboard.entrypoint",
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
