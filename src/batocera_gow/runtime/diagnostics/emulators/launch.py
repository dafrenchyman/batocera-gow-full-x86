"""Owned emulator launcher runtime operations."""

import os
import re
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.configuration import (
    DUCKSTATION_ARGUMENT_FIELDS,
    DUCKSTATION_SETTINGS,
    DUCKSTATION_VISUAL_ARGUMENT_FIELDS,
    LAUNCH_ROMS,
    MAX_X11_VISUAL,
    PROFILE,
    XEMU_CONFIG,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    ExitBudgets,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.renderer.actor import clock_record
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.duckstation.install import (
    OVERRIDE_NAME,
    command_asset,
    launcher_environment,
)
from batocera_gow.runtime.emulators.media.records import read_selection
from batocera_gow.runtime.emulators.media.selection import select_stock_mrboom
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.emulators.source_logs import validate_duckstation_logs
from batocera_gow.runtime.emulators.xenia import install as xenia_install
from batocera_gow.runtime.input.process_pins import process_stat
from batocera_gow.runtime.input.processes import ArgumentsPendingError
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.session.process import unreaped_child_identity
from batocera_gow.runtime.stock_contract import (
    STOCK_LOOKUP_REFUSAL,
    STOCK_UNKNOWN_EMULATOR,
)

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class LauncherRuntime:
    """Borrow the probe lifetime for launcher runtime operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def validate_launch_selection(self) -> None:
        """Revalidate the selected media immediately before the stock launch."""
        verified = read_selection(
            self.probe.directory / "selection.json",
            self.probe.roms_view,
            catalog_path=self.probe.catalog_path,
            image_selection=self.probe.stock.selection,
        )
        if self.probe.case.system == "mrboom":
            shipped = select_stock_mrboom(self.probe.roms_view)
            require(
                (verified.system, verified.entry, verified.members)
                == (shipped.system, shipped.entry, shipped.members),
                "Shipped MrBoom content changed before stock launch",
            )
        require(
            verified == self.probe.selection,
            "Selected media identity changed before stock launch",
        )

    def validate_source_log_before_launch(self) -> None:
        """Recheck the private bounded writer mount before stock creation."""
        validate_duckstation_logs(
            DUCKSTATION_SETTINGS.parent,
            expected_mount=record(self.probe.result["source_log_containment"]),
        )

    def launcher_configuration(self) -> tuple[list[str], dict[str, str] | None]:
        """Apply only the selected backend's existing launcher configuration."""
        environment = None
        prefix = [self.probe.stock.launcher]
        if self.probe.case.backend == "xenia-canary":
            prefix = xenia_install.launcher_prefix(
                installed=PROFILE.parent / xenia_install.OVERRIDE_NAME,
                asset=xenia_install.command_asset(
                    RUNTIME_ROOT, self.probe.stock.selection
                ),
                selection=self.probe.stock.selection,
                emulator=self.probe.case.backend,
                core=self.probe.case.core,
            )
        if self.probe.case.backend == "duckstation":
            environment = launcher_environment(
                PROFILE.parent / OVERRIDE_NAME,
                command_asset(RUNTIME_ROOT, self.probe.stock.selection),
                os.environ,
                selection=self.probe.stock.selection,
            )
            self.validate_source_log_before_launch()
        elif self.probe.case.system == "mrboom" and self.probe.mrboom_display == "x11":
            # Disposable MrBoom-only stock setting chooses RetroArch's context;
            # SDL_VIDEODRIVER alone only configures a context already using SDL.
            with Path("/userdata/system/batocera.conf").open(
                "a", encoding="utf-8"
            ) as configuration:
                configuration.write("\nmrboom.retroarch.video_context_driver=gl_sdl\n")
            environment = {**os.environ, "SDL_VIDEODRIVER": "x11"}
        return prefix, environment

    def launch(self, arguments: Sequence[str]) -> None:
        """Start the owned stock launcher after validating media identity."""
        self.probe.permission()
        self.validate_launch_selection()
        if self.probe.stock.legacy and (
            self.probe.case.system == "mrboom"
            or self.probe.case.backend == "xenia-canary"
        ):
            self.probe.legacy_default.prepare_legacy_default_context()
        prefix, environment = self.launcher_configuration()
        lookup_control = self.probe.control == "launcher-error"
        launcher_clock = None
        if lookup_control:
            require(
                self.probe.case.backend == "libretro",
                "Stock lookup control requires libretro",
            )
            launcher_clock = clock_record()
            self.probe.boundary = "stock-launcher"
        emulator = STOCK_UNKNOWN_EMULATOR if lookup_control else self.probe.case.backend
        # Start the sole bounded consumer before the launcher can emit or exit.
        require(
            self.probe.launcher is None or self.probe.launcher.poll() is not None,
            "Prior owned stock launcher is still running",
        )
        self.probe.launcher = None
        self.probe.launcher_start = None
        self.probe.launcher_output, writer = PrivateOutput.open_pipe()
        started = time.monotonic()
        operation: dict[str, object] = {
            "status": "entered",
            "started_monotonic": started,
            "output_observation": "ready-before-creation",
            "role": "stock-launcher",
        }
        if lookup_control:
            operation["clock"] = launcher_clock
            operation["request"] = {
                "path": prefix[0],
                "system": self.probe.case.system,
                "emulator": emulator,
                "core": self.probe.case.core,
                "selection_identity": self.probe.selection.identity,
            }
        self.probe.result["launcher_operation"] = operation
        try:
            name = (
                "xenia-" + self.probe.xenia_phase + "-stock-launcher-operation.json"
                if self.probe.case.backend == "xenia-canary"
                else "stock-launcher-operation.json"
            )
            publish_json(self.probe.directory / name, operation)
            command = [
                *prefix,
                "-system",
                self.probe.case.system,
                "-rom",
                str(LAUNCH_ROMS / self.probe.selection.entry),
                "-emulator",
                emulator,
                "-core",
                self.probe.case.core,
                *arguments,
            ]
            if self.probe.case.backend == "duckstation":
                self.probe.launcher = SourceLogLauncher.start(
                    command=command, stdout=writer, env=environment
                )
            else:
                self.probe.launcher = subprocess.Popen(  # noqa: S603 - stock launcher, validated media argv.
                    command, stdout=writer, stderr=subprocess.STDOUT, env=environment
                )
        finally:
            os.close(writer)
        if isinstance(self.probe.launcher, SourceLogLauncher):
            operation["supervisor"] = {
                "pid": self.probe.launcher.owner.pid,
                "start": self.probe.launcher.owner_start,
            }
            self.observe_source_log_launcher()
            if self.probe.desktop is None:
                self.probe.display.open_desktop()
            return
        self.record_direct_launcher(
            launcher=self.probe.launcher,
            operation=operation,
            lookup_control=lookup_control,
        )
        if lookup_control:
            self.probe.result["intentional_fault"] = {
                "control": self.probe.control,
                "boundary": "stock-launcher",
                "applied": True,
                "emulator": emulator,
                "core": self.probe.case.core,
                "launcher": {
                    "pid": self.probe.launcher.pid,
                    "start": self.probe.launcher_start,
                },
            }
            self.wait_for_stock_lookup_refusal(started)
        if (
            self.probe.stock.legacy or self.probe.case.backend != "libretro"
        ) and self.probe.desktop is None:
            self.probe.display.open_desktop()

    def record_direct_launcher(
        self,
        *,
        launcher: subprocess.Popen[bytes],
        operation: dict[str, object],
        lookup_control: bool,
    ) -> None:
        """Bind an early refusal even if the owned, unreaped child is a zombie."""
        operation["pid"] = launcher.pid
        try:
            self.probe.launcher_start = (
                unreaped_child_identity(launcher)[1]
                if lookup_control
                else process_stat(launcher.pid)[1]
            )
        except (ProcessLookupError, FileNotFoundError):
            operation["process_coverage"] = "missed"
        except OSError as error:
            operation["process_coverage"] = "unavailable"
            operation["observation_error"] = {
                "class": type(error).__name__,
                "errno": error.errno,
            }
            raise
        else:
            operation.update(
                process_coverage="observed", start=self.probe.launcher_start
            )
        operation["status"] = "returned"

    def wait_for_stock_lookup_refusal(self, started: float) -> None:
        """Observe the owned launcher's natural lookup exit before cleanup."""
        launcher = self.probe.active_launcher()
        output = self.probe.launcher_output
        require(
            self.probe.launcher_start is not None and self.probe.launcher_start > 0,
            "Original stock lookup launcher identity unavailable",
        )
        if output is None:
            message = "Private stock lookup output unavailable"
            raise ProbeError(message)
        budgets = ExitBudgets()
        deadline = started + budgets.startup
        while time.monotonic() < deadline:
            self.probe.permission()
            code = launcher.poll()
            if code is not None:
                remaining = deadline - time.monotonic()
                complete = (
                    output.read_complete(timeout=remaining) if remaining > 0 else None
                )
                if (
                    complete is not None
                    and time.monotonic() < deadline
                    and self.probe.stock.rejects_unknown_emulator(complete, code)
                ):
                    self.probe.publication.retain_launcher_output()
                    self.probe.publication.retain_boundary("launcher-exit")
                    if time.monotonic() >= deadline:
                        break
                    raise TransitionError(STOCK_LOOKUP_REFUSAL)
                message = "Original launcher did not prove the stock lookup refusal"
                raise TransitionError(message)
            self.probe.processes.pin_emulator()
            if self.probe.emulator_identity is not None:
                message = "Unexpected emulator launched during stock lookup control"
                raise TransitionError(message)
            time.sleep(max(0, min(budgets.poll, deadline - time.monotonic())))
        message = "Stock lookup launcher deadline expired"
        raise TransitionError(message)

    def observe_source_log_launcher(self) -> dict[str, object]:
        """Bind only the original stock child reported on the private channel."""
        launcher = self.probe.active_launcher()
        if not isinstance(launcher, SourceLogLauncher):
            message = "DuckStation stock launch supervisor missing"
            raise ProbeError(message)
        proof = launcher.observation()
        if not self.probe.termination_observed:
            self.probe.result["source_log_supervision"] = proof
        errno = proof["errno"]
        if isinstance(errno, int):
            message = "DuckStation supervised stock launch failed"
            raise OSError(errno, message)
        if launcher.identity is not None and self.probe.launcher_start is None:
            self.probe.launcher_start = launcher.identity.start
            operation = record(self.probe.result["launcher_operation"])
            operation.update(
                pid=launcher.pid,
                start=launcher.identity.start,
                process_coverage="observed",
                status="returned",
            )
        return proof

    def validate_emulator_command(self, path: Path) -> None:
        """Require stock backend argv before accepting a candidate child process."""
        payload = (path / "cmdline").read_bytes()
        if not payload and self.probe.case.backend == "duckstation":
            message = "Process arguments not yet observable"
            raise ArgumentsPendingError(message)
        command = payload.split(b"\0")
        if self.probe.case.backend == "libretro":
            require(
                b"-L" in command
                and command.count(b"-L") == 1
                and command.index(b"-L") + 1 < len(command)
                and command[command.index(b"-L") + 1]
                == os.fsencode(self.probe.core_path),
                "Actual emulator core command differs",
            )
        elif self.probe.case.backend == "xemu":
            require(
                command[1:] == [b"-config_path", os.fsencode(XEMU_CONFIG), b""],
                "Actual xemu stock command differs",
            )
        elif self.probe.case.backend == "xenia-canary":
            require(
                xenia_install.selected_canary_command(
                    [os.fsdecode(item) for item in command if item],
                    str(LAUNCH_ROMS / self.probe.selection.entry),
                    selection=self.probe.stock.selection,
                ),
                "Actual selected Xenia PE/guest command differs",
            )
        else:
            arguments = command[1:]
            visual = None
            if arguments[:1] == [b"-visual"]:
                require(
                    self.probe.case.renderer == "OpenGL"
                    and len(arguments) == DUCKSTATION_VISUAL_ARGUMENT_FIELDS
                    and re.fullmatch(rb"0x[0-9a-f]+", arguments[1])
                    and 0 < int(arguments[1], 16) <= MAX_X11_VISUAL,
                    "Actual DuckStation Qt visual argument differs",
                )
                visual = arguments[1].decode("ascii")
                arguments = arguments[2:]
            require(
                arguments[:3] == [b"-batch", b"-nogui", b"--"]
                and len(arguments) == DUCKSTATION_ARGUMENT_FIELDS
                and arguments[3]
                == os.fsencode(LAUNCH_ROMS / self.probe.selection.entry)
                and arguments[4] == b""
                and (visual is not None)
                == (self.probe.case.renderer == "OpenGL" and self.probe.stock.legacy),
                "Actual DuckStation stock command differs",
            )
            self.probe.result["qt_visual"] = visual
