"""Observe selected-disc launch readiness and real emulator shutdown boundaries."""

import importlib.util
import json
import os
import select
import struct
import subprocess
import sys
import zlib
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Protocol, runtime_checkable
from unittest.mock import patch
from uuid import uuid4

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    ExitBudgets,
    Observation,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.operations import (
    runtime_operations,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.media.models import MediaMember, MediaSelection
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.input.process_pins import live, process_stat

if TYPE_CHECKING:
    from tests.integration.local.runtime.diagnostics.emulators.global_patches import (
        PatchOperation,
    )


@runtime_checkable
class PatchFixture(Protocol):
    """Type the adjacent fixture module used by isolated executable consumers."""

    patched_original_global: "PatchOperation"
    set_original_global: Callable[[str, object], None]


patch_spec = importlib.util.spec_from_file_location(
    "emulator_global_patches", Path(__file__).parents[1] / "global_patches.py"
)
if patch_spec is None or patch_spec.loader is None:
    message = "Owned emulator global-patch fixture is unavailable"
    raise ImportError(message)


def _checked_patch_fixture(module: object) -> PatchFixture:
    """Admit the executed module through its actual structural namespace."""
    if not isinstance(module, PatchFixture):
        message = "Owned executable fixture contract is unavailable"
        raise TypeError(message)
    return module


patch_fixture_module = importlib.util.module_from_spec(patch_spec)
patch_spec.loader.exec_module(patch_fixture_module)
patch_fixture = _checked_patch_fixture(patch_fixture_module)

if TYPE_CHECKING:
    from .standalone_process import Stage


@runtime_checkable
class ProcessFixture(Protocol):
    """Type the directly loaded adjacent fixture's process observer factory."""

    install_process_observers: Callable[
        ..., tuple[Callable[..., None], Callable[[], None]]
    ]


process_spec = importlib.util.spec_from_file_location(
    "standalone_process", Path(__file__).with_name("standalone_process.py")
)
if process_spec is None or process_spec.loader is None:
    message = "Owned standalone process fixture is unavailable"
    raise ImportError(message)


def _checked_process_fixture(module: object) -> ProcessFixture:
    """Admit the executed module through its actual structural namespace."""
    if not isinstance(module, ProcessFixture):
        message = "Owned executable fixture contract is unavailable"
        raise TypeError(message)
    return module


process_fixture_module = importlib.util.module_from_spec(process_spec)
process_spec.loader.exec_module(process_fixture_module)
process_fixture = _checked_process_fixture(process_fixture_module)


def main() -> None:
    """Run the launch observation with explicitly owned fixture patches."""
    with ExitStack() as patches:
        observe_launch(patches)


def observe_launch(patches: ExitStack) -> None:  # noqa: C901, PLR0915  # One owned process lifetime retains the original scenario boundaries.
    """Exercise real child lifetimes across launch and shutdown boundaries."""
    directory, case, loss = (Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    disc = directory / "selected.iso"
    image = bytearray(67584)
    image[65536:65556] = b"MICROSOFT*XBOX*MEDIA"
    image[65536 + 2028 : 65536 + 2048] = b"MICROSOFT*XBOX*MEDIA"
    struct.pack_into("<II", image, 65536 + 20, 0, 0)
    disc.write_bytes(image)
    config = directory / "xemu.toml"
    config.write_text(
        "[sys.files]\ndvd_path = " + json.dumps(str(disc)), encoding="utf-8"
    )
    patch_fixture.set_original_global("XEMU_CONFIG", config)
    # Empty-root XDVDFS metadata is synthetic, not bootable console content.
    child = subprocess.Popen(  # noqa: S603  # Fixed checked child script; owned disc and mode argv.
        [
            sys.executable,
            str(Path(__file__).with_name("consumer_standalone_launch.py")),
            str(disc),
            loss,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    def command(value: bytes, expected: bytes) -> None:
        child_input.write(value)
        child_input.flush()
        if not select.select([child_output], [], [], 2)[0]:
            message = "Owned child response timed out"
            raise RuntimeError(message)
        if child_output.readline() != expected:
            message = "Unexpected owned child response"
            raise RuntimeError(message)

    assert child.stdin is not None
    assert child.stdout is not None
    assert child.stderr is not None
    child_input, child_output = child.stdin, child.stdout
    probe = diagnostic_probe.EmulatorProbe(directory, case=case, roms_view=directory)
    if probe.case.backend == "xemu":
        probe.result["backend_identity"] = {"reported_version": {"version": "0.8.134"}}
    info = disc.stat()
    member = MediaMember(
        str(disc),
        (info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns),
        len(image),
    )
    selection_id = uuid4().hex
    probe.selection = MediaSelection(
        probe.case.system, str(disc), (member,), selection_id
    )
    probe.result["media"] = {
        "identity": selection_id,
        "route": "existing-readonly-mounted-private-media",
        "private_record": "selection.json",
    }
    probe.launcher = child
    probe.launcher_start = process_stat(child.pid)[1]
    launcher_start = probe.launcher_start
    probe.emulator_fd = os.pidfd_open(child.pid)
    emulator_fd = probe.emulator_fd
    probe.emulator_identity = ProcessIdentity(child.pid, probe.launcher_start)
    probe.launcher_output = PrivateOutput(child.stderr)
    launcher_output = probe.launcher_output
    stage: Stage = {
        "lost": False,
        "pressed": False,
        "released": False,
        "shutdown_live": False,
    }

    exit_child, zombie_leader = process_fixture.install_process_observers(
        patches=patches,
        child=child,
        child_input=child_input,
        emulator_fd=emulator_fd,
        stage=stage,
        loss=loss,
        command=command,
    )

    class Display:
        """Control only the owned child's visible and active window observations."""

        visible: bool = True
        unavailable: bool = False

        def active_pid(self) -> int | None:
            """Return the owned child while display observations remain available."""
            if self.unavailable:
                message = "Owned display gone during shutdown"
                raise FileNotFoundError(message)
            return child.pid if self.visible else None

        def render_window(
            self, pid: int, *, application: str, xemu_version: str | None = None
        ) -> bool:
            """Return the selected launch window's controlled visibility."""
            del pid, application, xemu_version
            if self.unavailable:
                message = "Owned render window gone during shutdown"
                raise FileNotFoundError(message)
            return self.visible

    display = Display()
    patches.enter_context(patch.object(probe, "desktop", display))

    if probe.case.backend == "libretro":
        # The child executable is the real mapped test stand-in for the core.
        # Only the unavailable GPU/window boundary is modeled here.
        probe.core_path = Path(f"/proc/{child.pid}/exe").resolve(strict=True)

        def libretro_display(_pinned: ProcessIdentity) -> int | None:
            stage.setdefault("display_checks", []).append(
                "after-chord" if stage["pressed"] else "before-chord"
            )
            active = display.active_pid()
            return active if display.visible else None

        patches.enter_context(
            patch.object(probe.display, "native_display", libretro_display)
        )

    def lose_readiness() -> None:
        if stage["lost"]:
            return
        stage["lost"] = True
        if loss.endswith("window"):
            display.visible = False
        else:
            command(b"close\n", b"closed\n")

    def png_chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 2, 0, 0, 0))
        + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00\xff\xff\xff"))
        + png_chunk(b"IEND", b"")
    )

    def capture(path: Path) -> dict[str, str]:
        path.write_bytes(png)
        if path.name == "emulator-before-exit.png" and loss.startswith("capture-"):
            lose_readiness()
        if path.name == "emulator-before-exit.png" and loss == "pre-chord-death":
            exit_child(reap=False)
        if path.name == "emulator-before-exit.png" and loss == "thread-pre-chord":
            zombie_leader()
        return {
            "path": path.name,
        }

    patches.enter_context(
        patch_fixture.patched_original_global("capture_checkpoint", capture)
    )
    patches.enter_context(
        patch_fixture.patched_original_global(
            "rendered_content", lambda path: path.read_bytes() == png
        )
    )
    patches.enter_context(
        patch_fixture.patched_original_global(
            "transport_ready", lambda _path: {"fixture": True}
        )
    )

    def consumption() -> bool:
        if stage["pressed"]:
            message = "Owned native configuration gone during shutdown"
            raise FileNotFoundError(message)
        return True

    patches.enter_context(
        patch.object(probe.input_route, "native_consumption", consumption)
    )
    patches.enter_context(
        patch.object(probe.duckstation_logs, "duckstation_renderer", consumption)
    )

    class Pad:
        """Trigger the controlled shutdown changes on native chord boundaries."""

        def __init__(self) -> None:
            """Own the held-key set for this single synthetic pad."""
            self.held: set[int] = set()

        def write(self, event_type: int, code: int, value: int) -> None:  # noqa: ARG002  # Preserve the native-pad write interface.
            """Track held keys without creating or qualifying a native device."""
            if value:
                self.held.add(code)
            else:
                self.held.discard(code)

        def syn(self) -> None:
            """Apply press and release observations to the real owned process."""
            if self.held == {1, 2} and (not stage["pressed"]):
                stage["pressed"] = True
                stage["chord_at"] = clock.value
                lose_readiness()
                display.visible = False
                if probe.case.backend != "libretro":
                    probe.display.standalone_output()
                stage["shutdown_live"] = live(emulator_fd)
                config.unlink()
                display.unavailable = True
            elif stage["pressed"] and (not self.held):
                stage["released"] = True
                if loss == "forced-teardown":
                    probe.forced = True
                if loss == "wrong-pid":
                    probe.emulator_identity = ProcessIdentity(
                        os.getpid(), process_stat(os.getpid())[1]
                    )
                if loss.startswith("thread-"):
                    zombie_leader()
                if loss == "thread-wrong-identity":
                    probe.emulator_identity = ProcessIdentity(
                        child.pid, launcher_start + 1
                    )

    patches.enter_context(patch.object(probe, "pad", Pad()))
    patches.enter_context(
        patch.object(
            probe,
            "evdev",
            SimpleNamespace(ecodes=SimpleNamespace(EV_KEY=1, EV_ABS=3)),
            create=True,
        )
    )
    patches.enter_context(
        patch.object(
            probe,
            "definition",
            {
                "guide_code": 1,
                "start_code": 2,
                "buttons": [1, 2],
                "axes": [],
                "hat": [],
            },
            create=True,
        )
    )
    if probe.case.system == "mrboom":

        def stock_exit(action: str) -> dict[str, str]:
            assert action == "exit"
            for code in (1, 2):
                probe.active_pad().write(probe.evdev.ecodes.EV_KEY, code, 1)
            probe.active_pad().syn()
            probe.chords.release_input()
            return {"route": "modeled-stock-exit-owned-pad-boundary"}

        patches.enter_context(patch.object(probe.chords, "stock_chord", stock_exit))

    native_guide_start = probe.chords.guide_start

    def guide_start() -> bool:
        completed = native_guide_start()
        if loss in ("thread-incomplete-press", "thread-incomplete-release"):
            key = "pressed" if loss == "thread-incomplete-press" else "released"
            chord = probe.result["chord"]
            assert isinstance(chord, dict)
            chord[key] = False
        return completed

    patches.enter_context(patch.object(probe.chords, "guide_start", guide_start))

    def permission() -> None:
        if loss == "thread-lease-loss" and stage.get("waiting_polls", 0) >= 2:
            message = "Owned inspection lease expired during worker shutdown"
            raise RuntimeError(message)
        input_permitted()

    patches.enter_context(patch.object(probe, "permission", permission))
    runtime_observe = probe.observation.observe

    def observe() -> Observation:
        row = runtime_observe()
        if stage.get("zombie") and live(emulator_fd):
            stage.setdefault("live_group_observations", []).append(
                {"alive": row.alive, "launcher_code": row.launcher_code}
            )
        return row

    patches.enter_context(patch.object(probe.observation, "observe", observe))

    class Clock:
        """Advance lifecycle deadlines without replacing real process observations."""

        value: float = 0.0

        def now(self) -> float:
            """Return elapsed synthetic lifecycle time in seconds."""
            return self.value

        def sleep(self, seconds: float) -> None:
            """Advance deadlines and drive the selected shutdown transition."""
            self.value += seconds
            if loss.startswith("interval-") and self.value >= 0.1:
                lose_readiness()
            if stage["released"] and child.poll() is None:
                if loss.startswith("thread-"):
                    stage["waiting_polls"] = stage.get("waiting_polls", 0) + 1
                    stage["waiting_live"] = live(emulator_fd)
                    stage["premature_termination"] = (
                        probe.result.get("termination_observation") is not None
                    )
                    if loss == "thread-timeout" or stage["waiting_polls"] < 4:
                        return
                child_input.write(b"exit\n")
                child_input.flush()
                child.wait(timeout=2)

    clock = Clock()
    transition = None
    failure = None
    failure_errno: int | None = None
    try:
        if not select.select([child_output], [], [], 2)[0]:
            message = "Owned child readiness timed out"
            raise RuntimeError(message)
        if child_output.readline() != b"ready\n":
            message = "Owned child failed to open selected disc"
            raise RuntimeError(message)
        try:
            transition = EmulatorLifecycle(
                runtime_operations(probe),
                clock,
                ExitBudgets(startup=1, before_chord=0.2, exit=1, poll=0.05),
            ).run()
        except (OSError, RuntimeError) as error:
            failure = type(error).__name__
            failure_errno = error.errno if isinstance(error, OSError) else None
        sys.stdout.write(
            json.dumps(
                {
                    "transition": transition,
                    "failure": failure,
                    "stage": stage,
                    "latest_display": probe.result.get("backend_display"),
                    "latest_readiness": probe.result.get("readiness_observation"),
                    "chord": probe.result.get("chord"),
                    "launch_failure_diagnostic": probe.result.get(
                        "launch_failure_diagnostic"
                    ),
                    "child_code": child.poll(),
                    "forced": probe.forced,
                    "failure_errno": failure_errno,
                    "process_failure": getattr(
                        probe, "process_observation_failure", None
                    ),
                    "identity": {"pid": child.pid, "start": probe.launcher_start},
                }
            )
            + "\n"
        )
    finally:
        patches.close()
        if child.poll() is None:
            child_input.write(b"exit\n")
            child_input.flush()
            child.wait(timeout=2)
        launcher_output.close()
        os.close(emulator_fd)
        child_input.close()
        child_output.close()


if __name__ == "__main__":
    main()
