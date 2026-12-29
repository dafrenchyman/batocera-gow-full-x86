"""Exercise the real service/socket with modeled kernel and stock event output."""

import json
import os
import select
import socket
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from typing import override

import pytest

import batocera_gow.runtime.input.lifecycle as input_lifecycle
import batocera_gow.runtime.input.shortcut.controls as input_shortcut_controls
import batocera_gow.runtime.input.shortcut.generation as input_shortcut_generation
import batocera_gow.runtime.input.shortcut.protocol as input_shortcut_protocol
import batocera_gow.runtime.input.shortcut.service as input_shortcut_service
from batocera_gow.runtime.input.confinement import confine_service
from batocera_gow.runtime.input.final_state import FinalKeyboard
from batocera_gow.runtime.input.gamepad import PadEdges, SessionGamepad
from batocera_gow.runtime.input.lifecycle import StockGameLifecycle
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.input.sources import EventNode
from tests.integration.local.runtime.input.shortcut.fixtures import (
    FinalFixture,
    GenerationFixture,
)

MODULE = (
    "tests.integration.local.runtime.input.shortcut.executable_fixtures.ordinary_chord"
)
EVENT = struct.Struct("llHHi")


class Writer:
    """Model only stock's final output while recording actual source edge order."""

    def __init__(self, output: int, mode: str) -> None:
        """Retain the actual output pipe and fixed source button model."""
        self.output, self.mode = output, mode
        self.source: list[list[int]] = []
        self.keys = [42, 1] if mode == "exit" else [42, 59]
        self.button = 315 if mode == "exit" else 304
        self.released = False
        self.guide_syn: float | None = None
        self.guide_held = False
        self.button_held = False
        self.core_input_leaked = False
        self.block_frames = {
            "menu-zero": 0,
            "menu-configured": 2,
            "menu-append": 8,
        }.get(mode, 5)

    def write(self, etype: int, code: int, value: int, /) -> None:
        """Record source edges and emit independently modeled stock key output."""
        self.source.append([etype, code, value])
        if code == 316:
            self.guide_held = bool(value)
        if code != self.button:
            return
        self.button_held = bool(value)
        if value and self.mode != "exit":
            self.core_input_leaked = (
                self.guide_syn is None
                or time.monotonic() - self.guide_syn < self.block_frames / 60
            )
        if not value:
            self.released = True
        if self.mode == "missing-release" and not value:
            return
        for _copy in range(2 if self.mode == "duplicate" else 1):
            for key in self.keys:
                os.write(self.output, EVENT.pack(0, 0, 1, key, value))

    def syn(self) -> None:
        """Keep frame submission separate from modeled key writes."""
        if self.guide_held and not self.button_held:
            self.guide_syn = time.monotonic()


class Pad(SessionGamepad):
    """Replace kernel creation only; retain production fixed edge validation."""

    # Base construction creates kernel input; this model borrows only a writer.
    def __init__(self, writer: Writer) -> None:  # pyright: ignore[reportMissingSuperCall]
        """Borrow the modeled writer with production fixed-edge validation."""
        self.definition = {"guide_code": 316, "start_code": 315}
        self.edges = PadEdges(writer=writer, buttons=[304, 315, 316], axes=[], hats=[])

    @override
    def close(self) -> None:
        self.edges.neutral()


class Node(EventNode):
    """Borrow the modeled event stream without creating an input device."""

    # Base construction acquires a device; this model borrows a pipe.
    def __init__(  # pyright: ignore[reportMissingSuperCall]
        self, path: Path, reader: int
    ) -> None:
        """Borrow the actual independently readable event pipe."""
        self.path, self.reader = path, reader

    @override
    def open(self) -> int:
        return os.dup(self.reader)


class Lifecycle(StockGameLifecycle):
    """Model compositor admission at its public kernel-inspection boundary."""

    def __init__(
        self,
        *,
        final: FinalFixture,
        compositor: OwnedProcess,
        root: Path,
        reader: int,
        mode: str,
    ) -> None:
        """Use production lifecycle state with independently modeled final events."""
        super().__init__(
            root=root,
            uid=1000,
            gid=1000,
            env={},
            final=final,
            compositor=compositor,
            check=lambda: None,
        )
        self.emulator = OwnedProcess(os.getpid())
        self.reader, self.mode, self.observations = reader, mode, 0
        self.selected_arguments = [
            "/usr/bin/retroarch",
            "--config",
            str(root / "retroarch.cfg"),
        ]
        if mode == "menu-append":
            self.selected_arguments.extend(["--appendconfig", str(root / "append.cfg")])
        self.emulator_identity = {"argv": self.selected_arguments.copy()}
        self.keyboard = FinalObservation(self)


class FinalObservation(FinalKeyboard):
    """Model only the original external final-state observation."""

    def __init__(self, owner: Lifecycle) -> None:
        """Borrow the fixture lifecycle and its original observation counter."""
        super().__init__(
            final=owner.final, compositor=owner.compositor, check=owner.check
        )
        self.owner = owner

    def state(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        """Observe the modeled original final FD without changing its lifetime."""
        self.owner.observations += 1
        info = os.fstat(self.owner.reader)
        descriptor = (
            self.owner.reader + 100
            if self.owner.mode == "changed-fd" and self.owner.observations > 1
            else self.owner.reader
        )
        return self.owner.final.summary(), [
            {
                "fd": descriptor,
                "node_identity": [info.st_dev, info.st_ino, info.st_rdev],
            }
        ]


def client(path: Path, action: str) -> None:
    """Run an actual confined UID1000 peer through the public request boundary."""
    confine_service(uid=1000, gid=1000, groups=[1000])
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as channel:
        channel.settimeout(5)
        channel.connect(str(path))
        input_shortcut_protocol.send_packet(
            channel, {"command": "stock-chord", "action": action}
        )
        sys.stdout.write(json.dumps(input_shortcut_protocol.packet(channel)))


def run(  # noqa: PLR0915 - one real socket transaction keeps modeled kernel boundaries and owned process/FD cleanup together.
    root: Path, mode: str
) -> dict[str, object]:
    """Drive one complete public socket call, recording source and final edges."""
    reader, output = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
    with (
        closing(OwnedProcess(os.getpid())) as compositor,
        pytest.MonkeyPatch.context() as patches,
    ):
        final = FinalFixture(root / "final")
        final.node = Node(final.path, reader)
        (root / "configuration").write_bytes(b"139")
        configuration = {
            "menu-zero": 'input_hotkey_block_delay = "0"\n',
            "menu-configured": (
                'input_hotkey_block_delay = "2"\ninput_hotkey_block_delay = "9"\n'
            ),
            "menu-append": 'input_hotkey_block_delay = "2"\n',
            "hotkey-include": '#include "unknown.cfg"\n',
            "hotkey-nonnumeric": 'input_hotkey_block_delay = "unknown"\n',
            "hotkey-long": 'input_hotkey_block_delay = "300"\n',
        }.get(mode, "")
        (root / "retroarch.cfg").write_text(configuration, encoding="utf-8")
        (root / "append.cfg").write_text(
            'input_hotkey_block_delay = "8"\n', encoding="utf-8"
        )
        if mode == "hotkey-unreadable":
            (root / "retroarch.cfg").unlink()
        service = input_shortcut_service.StockShortcutService(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env={},
            final=final,
            compositor=compositor,
            check=lambda: None,
        )
        writer = Writer(output, mode)
        active = GenerationFixture(
            root=root,
            uid=1000,
            gid=1000,
            groups=[1000],
            env={},
            final=final,
            compositor=compositor,
            check=lambda: None,
            generation=1,
        )
        active.start()
        service.active = active
        service.controls.pad = Pad(writer)
        lifecycle = Lifecycle(
            final=final, compositor=compositor, root=root, reader=reader, mode=mode
        )
        service.stock = lifecycle
        patches.setattr(
            input_lifecycle,
            "command_line",
            lambda _pid: (
                lifecycle.selected_arguments.copy()
                + (["--unexpected"] if mode == "changed-emulator" else [])
            ),
        )
        patches.setattr(
            input_shortcut_controls,
            "command_line",
            lambda _pid: ["/usr/bin/python3", "/opt/gow-full-x86/emulator_probe.py"],
        )
        patches.setattr(
            input_shortcut_generation,
            "final_input_descriptors",
            lambda *_args: [reader],
        )
        patches.setattr(
            input_shortcut_controls,
            "stock_details",
            lambda *_args: {
                "context": ["retroarch", {"menu": [42, 59], "exit": [42, 1]}]
            },
        )
        patches.setattr(
            input_shortcut_controls,
            "read_ioctl_bits",
            lambda **_kwargs: [42] if mode == "not-neutral" and writer.released else [],
        )
        real_samefile = Path.samefile

        def executable(path: Path, other: str | os.PathLike[str]) -> bool:
            return (
                True
                if str(path).startswith("/proc/") and path.name == "exe"
                else real_samefile(path, other)
            )

        patches.setattr(Path, "samefile", executable)
        action = "exit" if mode == "exit" else "menu"
        child = subprocess.Popen(  # noqa: S603 - fixed fixture client module and closed action, never a shell.
            [sys.executable, "-m", MODULE, "client", str(service.path), action],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            if not select.select([service.listener], [], [], 5)[0]:
                msg = "Ordinary control peer did not connect"
                raise TimeoutError(msg)
            service.tick()
            stdout, stderr = child.communicate(timeout=5)
            if child.returncode or stderr:
                raise RuntimeError((child.returncode, stderr))
            response: object = json.loads(stdout)
            if not isinstance(response, dict):
                msg = "Missing ordinary control response"
                raise ValueError(msg)  # noqa: TRY004 - malformed external control JSON.
            result: dict[str, object] = {
                str(key): value for key, value in response.items()
            }
            result["source_edges"] = writer.source.copy()
            result["held"] = (
                len(service.controls.pad.edges.held) if service.controls.pad else -1
            )
            result["core_input_leaked"] = writer.core_input_leaked
            return result
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=5)
            service.close()
            os.close(reader)
            os.close(output)


def main() -> None:
    """Own temporary filesystem/process resources only, never kernel input."""
    if sys.argv[1] == "client":
        client(Path(sys.argv[2]), sys.argv[3])
        return
    with tempfile.TemporaryDirectory(
        prefix="gow-ordinary-chord-", dir="/run"
    ) as temporary:
        root = Path(temporary)
        root.chmod(0o755)
        sys.stdout.write(json.dumps(run(root, sys.argv[1])))


if __name__ == "__main__":
    main()
