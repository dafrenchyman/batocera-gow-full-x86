"""Own the complete opt-in keyboard source, control and evidence lifetime."""

import json
import os
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.frontend import keyboard_client
from batocera_gow.runtime.diagnostics.input.inspection.keyboard import (
    native_keyboard_observation,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.control import keyboard_control_object
from batocera_gow.runtime.input.inspection import native_keyboard_inspection
from batocera_gow.runtime.input.lease import require_input_lease
from batocera_gow.runtime.input.process_pins import OwnedProcess, process_stat
from batocera_gow.runtime.input.processes import native_init_identity, process_receipt
from batocera_gow.runtime.input.requests import filesystem_identity
from batocera_gow.runtime.input.sources import EventNode, Source

from . import cleanup, control, evidence, observation, protocol, source

if TYPE_CHECKING:
    import socket

    from batocera_gow.runtime.input.devices import UdevMonitor
    from batocera_gow.runtime.input.udev import UdevPublisher


class KeyboardDiagnostic:
    """Keep diagnostic source lifetime strictly inside the stock daemon lifetime."""

    def __init__(  # noqa: PLR0913 - explicit owner, final, compositor, app identity and fixed helper boundary.
        self,
        *,
        env: Mapping[str, str],
        uid: int,
        gid: int,
        focus_command: Sequence[str],
        final: Source,
        compositor: OwnedProcess,
        check: Callable[[], None],
        root: Path = protocol.ROOT,
    ) -> None:
        """Pin the existing final and expose only a one-client diagnostic control."""
        if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
            message = "Keyboard diagnostic requires the existing root owner"
            raise DiagnosticError(message)
        self.env, self.uid, self.gid = dict(env), uid, gid
        self.focus_command = list(focus_command)
        self.final, self.compositor, self.check = final, compositor, check
        self.role_env = {
            "PATH": "/usr/bin:/usr/sbin:/bin:/sbin",
            "HOME": "/userdata/system",
            "LANG": "C.UTF-8",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": "/opt/gow-full-x86",
            "DBUS_SYSTEM_BUS_ADDRESS": env["DBUS_SYSTEM_BUS_ADDRESS"],
        }
        self.root = root
        self.binding: dict[str, object] | None = None
        self.client: OwnedProcess | None = None
        self.client_env: dict[str, str] = {}
        self.client_identity: dict[str, object] | None = None
        self.focus: dict[str, object] | None = None
        self.display: dict[str, object] | None = None
        self.frontend: OwnedProcess | None = None
        self.frontend_identity: dict[str, object] | None = None
        self.holder: subprocess.Popen[bytes] | None = None
        self.holder_pin: OwnedProcess | None = None
        self.channel: socket.socket | None = None
        self.node: EventNode | None = None
        self.reader: int | None = None
        self.final_reader: int | None = None
        self.publisher: UdevPublisher | None = None
        self.monitor: UdevMonitor | None = None
        self.context_pin: dict[str, object] | None = None
        self.phase = "absent"
        self.holder_receipt: dict[str, object] | None = None
        self.source_receipt: dict[str, object] | None = None
        self.raw_events: list[list[int]] = []
        self.final_events: list[list[int]] = []
        self.observations: dict[str, object] = {
            "add": None,
            "remove": None,
            "details_admitted": None,
            "details_withdrawn": None,
            "raw": self.raw_events,
            "final": self.final_events,
            "neutral": True,
        }
        self.history: list[dict[str, object]] = []
        self.root_phases: list[dict[str, object]] = []
        self.cleanup: dict[str, object] = {}
        self.closed = False
        self.inspection_held = False
        self.last_focus = 0.0
        self.expires: float | None = None
        self.supervisor = OwnedProcess(os.getpid())
        self.final_receipt: dict[str, object] = {}
        self.control: control.KeyboardControl | None = None
        try:
            self.final_receipt = evidence.observe_final(self)
            evidence.publish(self)
            self.control = control.KeyboardControl(
                path=root / "keyboard.sock",
                uid=uid,
                gid=gid,
                admit=self.admit,
                guard=self.guard,
                perform=self.perform,
                abort=self.withdraw,
            )
        except BaseException:
            self.close()
            raise

    @contextmanager
    def inspection(self) -> Iterator[None]:
        """Reuse only this single-threaded owner's held transition lock."""
        if self.inspection_held:
            yield
            return
        with native_keyboard_inspection():
            self.inspection_held = True
            try:
                yield
            finally:
                self.inspection_held = False

    def admit(self, client: OwnedProcess) -> None:
        """Pin the fixed observer peer, its display and the active stock frontend."""
        self.binding = protocol.load_keyboard_request(self.env)
        self.client = client
        self.client_identity = process_receipt(client)
        self.ancestry(client.pid)
        command = Path(f"/proc/{client.pid}/cmdline").read_bytes().split(b"\0")
        if command != [
            os.fsencode(sys.executable),
            b"/opt/gow-full-x86/native_frontend.py",
            b"",
        ]:
            message = "Keyboard control peer is not the fixed frontend observer"
            raise DiagnosticError(message)
        self.expires = time.monotonic() + protocol.MAX_SOURCE_LIFETIME
        raw = Path(f"/proc/{client.pid}/environ").read_bytes()
        if len(raw) > protocol.MAX_RECEIPT:
            message = "Keyboard client environment exceeded bound"
            raise DiagnosticError(message)
        values = dict(item.split(b"=", 1) for item in raw.split(b"\0") if b"=" in item)
        for key in ("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY"):
            text = values.get(key.encode())
            if text is not None:
                self.client_env[key] = text.decode()
        if not self.client_env.get("WAYLAND_DISPLAY") or not self.client_env.get(
            "XDG_RUNTIME_DIR"
        ):
            message = "Keyboard client has no authenticated inner Wayland display"
            raise DiagnosticError(message)
        self.display = self.display_receipt()
        self.focus = self.observe_focus()
        frontend_pid = self.focus.get("pid")
        if type(frontend_pid) is not int:
            message = "Keyboard active frontend PID absent"
            raise DiagnosticError(message)
        self.frontend = OwnedProcess(frontend_pid)
        self.frontend_identity = process_receipt(self.frontend)
        self.ancestry(frontend_pid)
        if Path(f"/proc/{frontend_pid}/exe").resolve().name != "emulationstation":
            message = "Keyboard active client is not stock ES"
            raise DiagnosticError(message)
        self.guard()
        evidence.publish(self)

    def display_receipt(self) -> dict[str, object]:
        """Observe the app-owned Wayland listener of the pinned compositor."""
        runtime = Path(self.client_env["XDG_RUNTIME_DIR"])
        display = self.client_env["WAYLAND_DISPLAY"]
        path = Path(display) if Path(display).is_absolute() else runtime / display
        if path.parent != runtime or runtime.resolve(strict=True) != runtime:
            message = "Keyboard Wayland socket is outside the owned runtime"
            raise DiagnosticError(message)
        info = path.lstat()
        matches = []
        for line in Path("/proc/net/unix").read_text().splitlines()[1:]:
            fields = line.split()
            if (
                len(fields) == protocol.UNIX_SOCKET_FIELDS
                and fields[7] == str(path)
                and fields[5] == "01"
            ):
                matches.append(fields[6])
        if (
            len(matches) != 1
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != self.uid
        ):
            message = "Keyboard Wayland listener identity is absent"
            raise DiagnosticError(message)
        target = "socket:[" + matches[0] + "]"
        owned = False
        for descriptor in Path(f"/proc/{self.compositor.pid}/fd").iterdir():
            try:
                owned = str(descriptor.readlink()) == target
            except FileNotFoundError:
                continue
            if owned:
                break
        if not owned:
            message = "Keyboard Wayland socket is not owned by the pinned compositor"
            raise DiagnosticError(message)
        return {
            "path": str(path),
            "identity": filesystem_identity(info),
            "listener_inode": int(matches[0]),
        }

    def ancestry(self, pid: int) -> None:
        """Require confined application ancestry beneath this exact supervisor."""
        seen: set[int] = set()
        while pid != 1:
            if pid <= 1 or pid in seen:
                message = "Keyboard client is outside owned init ancestry"
                raise DiagnosticError(message)
            seen.add(pid)
            fields = protocol.status(pid)
            if (
                fields.get("Uid", "").split() != [str(self.uid)] * 4
                or fields.get("Gid", "").split() != [str(self.gid)] * 4
                or fields.get("NoNewPrivs") != "1"
                or any(
                    int(fields.get(key, "-1"), 16) != 0
                    for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
                )
                or "0" in fields.get("Groups", "").split()
            ):
                message = "Keyboard client lost confined application identity"
                raise DiagnosticError(message)
            pid, _ = process_stat(pid)
            # The root native session is the allowed boundary for app descendants.
            if pid == self.supervisor.pid:
                break
        if self.binding is None or self.binding.get("init") != native_init_identity():
            message = "Keyboard owned init binding changed"
            raise DiagnosticError(message)

    def observe_focus(self) -> dict[str, object]:
        """Observe focus inside this owner's single inspection scope."""
        with self.inspection():
            return self.observe_focus_locked()

    def observe_focus_locked(self) -> dict[str, object]:
        """Run the fixed unprivileged focus observer within its existing bound."""
        result = subprocess.run(  # noqa: S603 - fixed generated setpriv argv runs only the immutable focus role.
            self.focus_command,
            env={**self.role_env, **self.client_env},
            cwd="/opt/gow-full-x86",
            capture_output=True,
            timeout=3,
            check=True,
        )
        if len(result.stdout) > protocol.MAX_RECEIPT:
            message = "Keyboard focus observation exceeded bound"
            raise DiagnosticError(message)
        self.last_focus = time.monotonic()
        return keyboard_control_object(json.loads(result.stdout))

    def guard(self, *, force_focus: bool = False) -> None:
        """Revalidate request, lease, source, client and original frontend authority."""
        self.check()
        if self.binding is None:
            return
        if self.expires is None or time.monotonic() >= self.expires:
            message = "Keyboard fixed source lifetime expired"
            raise InterruptedError(message)
        if protocol.load_keyboard_request(self.env) != self.binding:
            message = "Keyboard request changed"
            raise DiagnosticError(message)
        require_input_lease(protocol.HOME / ".native-control/lease")
        if self.display_receipt() != self.display:
            message = "Keyboard pinned Wayland listener changed"
            raise DiagnosticError(message)
        if (
            not self.compositor.valid()
            or evidence.observe_final(self) != self.final_receipt
        ):
            message = "Keyboard same-final identity or admission changed"
            raise DiagnosticError(message)
        if self.client is None or process_receipt(self.client) != self.client_identity:
            message = "Keyboard control client changed"
            raise DiagnosticError(message)
        self.ancestry(self.client.pid)
        if (
            self.frontend is not None
            and process_receipt(self.frontend) != self.frontend_identity
        ):
            message = "Keyboard focused frontend died"
            raise DiagnosticError(message)
        if (
            force_focus or time.monotonic() - self.last_focus >= protocol.FOCUS_INTERVAL
        ) and self.observe_focus() != self.focus:
            message = "Keyboard frontend focus, flag or effective binding changed"
            raise DiagnosticError(message)
        if self.holder_pin is not None and not self.holder_pin.valid():
            message = "Keyboard source holder died"
            raise DiagnosticError(message)

    def tick(self) -> None:
        """Service only the enabled fixture while the ordinary final stays live."""
        if self.control is not None:
            self.control.tick()

    def details(self) -> dict[str, object]:
        """Observe stock mapping inside this owner's single inspection scope."""
        with self.inspection():
            return observation.details_locked(self)

    def perform(self, phase: str) -> dict[str, object]:
        """Complete one control phase before independent observation and publication."""
        with self.inspection():
            try:
                if phase == "idle":
                    source.create(self)
                elif phase in ("down", "up"):
                    source.edge(self, phase)
                else:
                    self.withdraw()
                if phase != "withdraw":
                    self.guard(force_focus=True)
                evidence.publish(self)
            except BaseException:
                self.withdraw()
                raise
        proof = self.root_observation()
        if len(self.root_phases) >= len(keyboard_client.KEYBOARD_PHASES) - 1:
            message = "Keyboard phase history already consumed"
            raise DiagnosticError(message)
        self.root_phases.append(
            {
                key: item
                for key, item in proof.items()
                if key not in ("receipt", "binding")
            }
        )
        self.root_phases[-1]["monotonic_ns"] = time.monotonic_ns()
        self.history.append(
            {
                "phase": self.phase,
                "monotonic_ns": time.monotonic_ns(),
                "raw": [list(event) for event in self.raw_events],
                "final": [list(event) for event in self.final_events],
                "neutral": self.observations["neutral"],
                "root_observation": {
                    key: proof[key]
                    for key in (
                        "phase",
                        "source_live",
                        "holder",
                        "creators",
                    )
                },
            }
        )
        value = evidence.publish(self)
        value["root_observation"] = self.root_observation()
        return value

    def root_observation(self) -> dict[str, object]:
        """Observe root evidence only outside this owner's transition lock."""
        if self.inspection_held:
            message = "Independent keyboard observation cannot nest a transition lock"
            raise DiagnosticError(message)

        return native_keyboard_observation(
            status=keyboard_control_object(
                json.loads(Path("/run/gow-full-x86-input-transport.json").read_bytes())
            ),
            uinput=Path("/dev/uinput").stat(),
            expected_init=keyboard_control_object(self.binding or {}).get("init"),
            binding=self.binding or {},
        )

    def withdraw(self) -> None:
        """Release/reap the holder and prove removal before the stock daemon stops.

        This never requires an input lease or live/focused frontend. Every cleanup
        action is attempted even if neutralization, notification or proof fails.
        Failure is retained in the receipt and raised, never labeled withdrawn.
        """
        with self.inspection():
            cleanup.withdraw_locked(self)

    def close(self) -> None:
        """Withdraw before the caller stops daemon/final, releasing all pins."""
        if self.closed:
            return
        self.closed = True
        try:
            if self.control is not None:
                self.control.close()
            else:
                self.withdraw()
        finally:
            if self.frontend is not None:
                self.frontend.close()
            self.supervisor.close()
