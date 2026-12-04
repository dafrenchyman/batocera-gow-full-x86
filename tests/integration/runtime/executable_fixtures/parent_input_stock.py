"""Reuse the installed native stock session and MrBoom probe for combined input.

Stock controller generation, shortcut processing, native rendering, process
admission, menu/exit and launcher checks use the installed implementation.
"""

import errno
import json
import os
import select
import signal
import struct
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import override

from batocera_gow.runtime.labwc_session import NativeSession
from batocera_gow.runtime.native_checks import stock_game_stop_receipt
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.runtime import (
    StateInitializer,
    account,
    initialize_library_cache,
)
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.session_process import ProcessFactory
from batocera_gow.runtime.stock_shortcut_service import StockShortcutService

from .parent_input_records import record

EVENT = struct.Struct("llHHi")
ROOT = Path("/shared")


class StockSession(NativeSession):
    """Observe only the exact session-owned final and inject its pointer control."""

    def __init__(
        self,
        process: ProcessFactory,
        now: Callable[[], float],
        sleep: Callable[[float], None],
        *,
        disconnect: bool = False,
    ) -> None:
        """Initialize independent observation state before any native allocation."""
        super().__init__(process, now, sleep)
        self.final_reader: int | None = None
        self.final_events: list[list[int]] = []
        self.final_summary: dict[str, object] | None = None
        self.motion_sent = False
        self.source_reader: int | None = None
        self.source_summary: dict[str, object] | None = None
        self.source_removed = False
        self.held_guide_observed = False
        self.source_events: list[list[int]] = []
        self.source_held: set[int] = set()
        self.guide_code: int | None = None
        self.disconnect = disconnect

    @override
    def check(self, children: Sequence[subprocess.Popen[bytes]]) -> None:
        super().check(children)
        service = self._shortcut
        if service is None or service.final.node is None:
            return
        if self.final_reader is None:
            self.final_reader = service.final.node.open()
            self.final_summary = service.final.summary()
        if (ROOT / "final-motion").exists() and not self.motion_sent:
            self.send_final_motion(service)
        while select.select([self.final_reader], [], [], 0)[0]:
            data = os.read(self.final_reader, EVENT.size * 64)
            if not data or len(data) % EVENT.size:
                message = "Invalid owned final observation"
                raise RuntimeError(message)
            self.final_events.extend(
                [kind, code, value]
                for _seconds, _microseconds, kind, code, value in EVENT.iter_unpack(
                    data
                )
                if kind in (1, 2)
            )
        if len(self.final_events) > 256:
            message = "Owned final input observation bound exceeded"
            raise RuntimeError(message)
        record(
            ROOT / "final-observation.json",
            {
                "schema": 1,
                "source": self.final_summary,
                "events": self.final_events,
                "motion_sent": self.motion_sent,
            },
        )
        if self.disconnect:
            self.observe_source(service)

    @override
    def close(self, grace: float = 3) -> None:
        """Collect the original root callback before NativeSession removes its root."""
        try:
            try:
                receipt = stock_game_stop_receipt()
            except FileNotFoundError:
                pass
            else:
                record(ROOT / "stock-evidence/stock-game-stop-receipt.json", receipt)
        finally:
            super().close(grace)

    def send_final_motion(self, service: StockShortcutService) -> None:
        """Write the explicit evdev comparison only through its exact owned creator."""
        creator = service.final.creator
        if creator is None:
            message = "Owned final creator is missing"
            raise RuntimeError(message)
        for kind, code, value in ((2, 0, 7), (2, 1, -4), (0, 0, 0)):
            payload = EVENT.pack(0, 0, kind, code, value)
            if os.write(creator, payload) != len(payload):
                message = "Partial owned final input write"
                raise RuntimeError(message)
        self.motion_sent = True

    def observe_source(self, service: StockShortcutService) -> None:
        """Independently retain actual Guide hold and original source withdrawal."""
        if self.source_removed:
            return
        pad = service.pad
        if self.source_reader is None:
            if pad is None or pad.source is None or pad.source.node is None:
                return
            self.source_reader = pad.source.node.open()
            self.source_summary = pad.source.summary()
            guide = pad.definition["guide_code"]
            assert isinstance(guide, int)
            self.guide_code = guide
        removed = self.read_source_events(self.source_reader)
        self.held_guide_observed |= self.guide_code in self.source_held
        if len(self.source_events) > 256:
            message = "Owned gamepad observation bound exceeded"
            raise RuntimeError(message)
        record(
            ROOT / "source-observation.json",
            {
                "schema": 1,
                "source": self.source_summary,
                "held_guide": self.guide_code in self.source_held,
                "events": self.source_events,
            },
        )
        if removed:
            os.close(self.source_reader)
            self.source_reader = None
            self.source_removed = True
            assert self.source_summary is not None
            node_absent = not Path(str(self.source_summary["node"])).exists()
            sysfs_absent = not Path(
                "/sys/devices/virtual/input",
                str(self.source_summary["sysname"]),
            ).exists()
            record(
                ROOT / "source-withdrawal.json",
                {
                    "schema": 1,
                    "status": "passed"
                    if self.held_guide_observed and node_absent and sysfs_absent
                    else "failed",
                    "source": self.source_summary,
                    "held_guide": self.held_guide_observed,
                    "reader_enodev": True,
                    "node_absent": node_absent,
                    "sysfs_absent": sysfs_absent,
                    "mechanism": (
                        "installed probe peer loss; production automatic source "
                        "neutralization and withdrawal"
                    ),
                    "events": self.source_events,
                },
            )

    def read_source_events(self, reader: int) -> bool:
        """Retain actual source edges until drained or the kernel reports ENODEV."""
        while select.select([reader], [], [], 0)[0]:
            try:
                data = os.read(reader, EVENT.size * 64)
            except OSError as error:
                if error.errno != errno.ENODEV:
                    raise
                return True
            if not data or len(data) % EVENT.size:
                message = "Invalid owned source observation"
                raise RuntimeError(message)
            for _seconds, _microseconds, kind, code, value in EVENT.iter_unpack(data):
                if kind != 1:
                    continue
                self.source_events.append([kind, code, value])
                if value == 1:
                    self.source_held.add(code)
                elif value == 0:
                    self.source_held.discard(code)
        return False

    def retain_withdrawal(self) -> None:
        """Inspect the original owned node after normal full-session teardown."""
        if self.source_reader is not None:
            os.close(self.source_reader)
            self.source_reader = None
        source = self.final_summary
        if source is None:
            return
        reader_removed = False
        if self.final_reader is not None:
            try:
                os.read(self.final_reader, EVENT.size * 64)
            except OSError as error:
                if error.errno != errno.ENODEV:
                    raise
                reader_removed = True
            finally:
                os.close(self.final_reader)
                self.final_reader = None
        node = Path(str(source["node"]))
        sysfs = Path("/sys/devices/virtual/input", str(source["sysname"]))
        node_absent = not node.exists()
        sysfs_absent = not sysfs.exists()
        terminal = ROOT / "parent-terminal-request.json"
        record(
            ROOT / "final-withdrawal.json",
            {
                "schema": 1,
                "status": "passed"
                if reader_removed and node_absent and sysfs_absent
                else "failed",
                "source": source,
                "reader_enodev": reader_removed,
                "node_absent": node_absent,
                "sysfs_absent": sysfs_absent,
                "scope": (
                    "terminal parent display teardown after successful stock lifecycle"
                )
                if terminal.exists()
                else (
                    "owned full-session teardown; "
                    "stock lifecycle reported independently"
                ),
                "held_parent": json.loads(terminal.read_text(encoding="utf-8"))
                if terminal.exists()
                else None,
            },
        )


def initialize_stock_home() -> None:
    """Seed a fresh container-layer home, never mount or adopt operator state."""
    selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
    account(1000, 1000)
    initialize_library_cache()
    StateInitializer(uid=1000, gid=1000, selection=selection).run()
    marker = Path("/home/retro/userdata/roms/mrboom/MrBoom.libretro")
    record(
        ROOT / "stock-home.json",
        {
            "schema": 1,
            "marker_present": marker.is_file(),
            "stock_marker_present": Path(
                "/usr/share/batocera/datainit/roms/mrboom/MrBoom.libretro"
            ).is_file(),
            "roms_directory": marker.parent.parent.is_dir(),
            "roms_symlink": marker.parent.parent.is_symlink(),
            "seed_marker_present": Path(
                "/home/retro/.gow-full-x86-stock-seed/roms/mrboom/MrBoom.libretro"
            ).is_file(),
        },
    )
    stock_run = Path("/var/run")
    stock_run.mkdir(parents=True, exist_ok=True)
    stock_run.chmod(0o1777)
    for path in (
        stock_run / "evmapy",
        stock_run / "batocera-overlays",
        stock_run / "squashfs",
    ):
        path.mkdir(parents=True, exist_ok=True)
        os.chown(path, 1000, 1000)
    for path in (stock_run / "evmapy/merged.keys", stock_run / "hud.config"):
        path.touch(exist_ok=True)
        os.chown(path, 1000, 1000)
    x11 = Path("/tmp/.X11-unix")  # noqa: S108 - required standard X11 socket in disposable container only.
    x11.mkdir(mode=0o1777, exist_ok=True)
    x11.chmod(0o1777)
    record(
        Path("/run/gow-full-x86-session.json"),
        {
            "runtime": "/shared/child",
            "display": "",
            "xauthority": "",
            "puid": 1000,
            "pgid": 1000,
            "display_backend": "stock-labwc",
        },
    )
    evidence = ROOT / "stock-evidence"
    assert evidence.is_dir()
    assert not evidence.is_symlink()
    assert Path("/home/retro/.native-evidence").is_dir()
    Path("/home/retro/.native-owner").write_text(
        "owned parent input fixture\n", encoding="ascii"
    )
    with Path("/userdata/system/batocera.conf").open("a", encoding="ascii") as stream:
        stream.write("\nmrboom.bezel=none\nmrboom.retroarch.video_refresh_rate=30\n")


def wait_for_marker(
    path: Path,
    children: Sequence[subprocess.Popen[bytes]],
    *,
    deadline: float,
    exited: str,
    expired: str,
) -> None:
    """Wait only while every explicitly owned child remains alive."""
    while not path.exists():
        if any(child.poll() is not None for child in children):
            raise RuntimeError(exited)
        if time.monotonic() >= deadline:
            raise TimeoutError(expired)
        time.sleep(0.01)


def reap_children(children: Sequence[subprocess.Popen[bytes] | None]) -> None:
    """Reap only children created by this finite fixture transaction."""
    for child in children:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)


def combined_client(backend: str) -> int:
    """Run the installed probe unchanged except its explicit title rendezvous."""
    environment = {
        **os.environ,
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
        "GOW_EMULATOR_CASE": "mrboom-mrboom",
        "GOW_MRBOOM_DISPLAY": backend,
        "GOW_PARENT_INPUT_CHECKPOINT": "1",
        "SDL_AUDIODRIVER": "dummy",
    }
    probe = subprocess.Popen(  # noqa: S603 - fixed installed Python/probe, disposable app environment.
        ["/usr/bin/python3", str(RUNTIME_ROOT / "emulator_probe.py")],
        env=environment,
    )
    receiver: subprocess.Popen[bytes] | None = None
    try:
        wait_for_marker(
            ROOT / "stock-checkpoint.json",
            (probe,),
            deadline=time.monotonic() + 60,
            exited="Installed stock probe exited before its title checkpoint",
            expired="Installed stock probe title readiness deadline",
        )
        receiver = subprocess.Popen(  # noqa: S603 - current interpreter and fixed owned receiver entry.
            [
                sys.executable,
                "/fixtures/parent_input.py",
                "client",
                "--backend",
                backend,
            ],
        )
        wait_for_marker(
            ROOT / "receiver-complete",
            (receiver, probe),
            deadline=time.monotonic() + 18,
            exited="Combined input consumer exited before completion",
            expired="Combined input receiver deadline",
        )
        (ROOT / "receiver-stop").touch()
        if receiver.wait(timeout=3) != 0:
            message = "Combined input receiver failed"
            raise RuntimeError(message)
        subprocess.run(  # noqa: S603 - fixed wlrctl command, stock backend-selected app identity.
            [
                "/usr/bin/wlrctl",
                "toplevel",
                "activate",
                "app_id:com.libretro.RetroArch"
                if backend == "wayland"
                else "title:RetroArch",
            ],
            timeout=2,
            check=True,
        )
        (ROOT / "stock-continue").touch()
        return probe.wait(timeout=60)
    finally:
        reap_children((receiver, probe))


def disconnect_client(backend: str) -> int:
    """Lose the authenticated probe peer without sending a controller release."""
    environment = {
        **os.environ,
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
        "GOW_EMULATOR_CASE": "mrboom-mrboom",
        "GOW_MRBOOM_DISPLAY": backend,
        "GOW_PARENT_INPUT_CHECKPOINT": "1",
        "GOW_PARENT_INPUT_HOLD_SOURCE": "1",
        "SDL_AUDIODRIVER": "dummy",
    }
    probe = subprocess.Popen(  # noqa: S603 - fixed installed Python/probe, disposable app environment.
        ["/usr/bin/python3", str(RUNTIME_ROOT / "emulator_probe.py")],
        env=environment,
    )
    receiver: subprocess.Popen[bytes] | None = None
    try:
        wait_for_marker(
            ROOT / "stock-checkpoint.json",
            (probe,),
            deadline=time.monotonic() + 60,
            exited="Installed held-source probe exited before title",
            expired="Installed held-source title deadline",
        )
        receiver = subprocess.Popen(  # noqa: S603 - current interpreter and fixed owned receiver entry.
            [
                sys.executable,
                "/fixtures/parent_input.py",
                "client",
                "--backend",
                backend,
            ],
        )
        deadline = time.monotonic() + 40
        wait_for_marker(
            ROOT / "disconnect-held-source",
            (receiver, probe),
            deadline=deadline,
            exited="Held-source consumer exited before owner-loss control",
            expired="Held-source owner-loss request deadline",
        )
        # SIGTERM is handled by the installed probe and would run its explicit
        # cleanup. Abrupt peer death must leave release to the production owner.
        probe.kill()
        status = probe.wait(timeout=3)
        if status != -signal.SIGKILL:
            message = "Owned probe did not terminate by the requested signal"
            raise RuntimeError(message)
        record(
            ROOT / "probe-owner-loss.json",
            {
                "schema": 1,
                "pid": probe.pid,
                "returncode": status,
                "release_sent_by_fixture": False,
            },
        )
        wait_for_marker(
            ROOT / "parent-terminal-request.json",
            (receiver,),
            deadline=deadline,
            exited="Parent receiver exited before terminal request",
            expired="Held parent terminal request deadline",
        )
        # Only parent display destruction may end this phase; no test release.
        return receiver.wait(timeout=15)
    finally:
        reap_children((receiver, probe))
