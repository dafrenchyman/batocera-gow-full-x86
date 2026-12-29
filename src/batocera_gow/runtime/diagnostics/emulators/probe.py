"""One stock launch, evidence and ordered cleanup lifetime."""

import importlib.util
import os
import subprocess
import time
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

import batocera_gow.runtime.input.gamepad as input_gamepad
from batocera_gow.runtime.diagnostics.emulators.backends.duckstation import Duckstation
from batocera_gow.runtime.diagnostics.emulators.backends.xemu import Xemu
from batocera_gow.runtime.diagnostics.emulators.capture import Capture
from batocera_gow.runtime.diagnostics.emulators.chords import Chords
from batocera_gow.runtime.diagnostics.emulators.cleanup import Cleanup
from batocera_gow.runtime.diagnostics.emulators.configuration import (
    ASSERTIONS,
    CATALOG,
    CONTROLS,
    DUCKSTATION_SETTINGS,
    ROMS,
)
from batocera_gow.runtime.diagnostics.emulators.display import Display
from batocera_gow.runtime.diagnostics.emulators.evidence import Publication
from batocera_gow.runtime.diagnostics.emulators.gamepad.api import (
    SDLAPI,
    EvdevAPI,
    GamepadDefinition,
    NativePad,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.session import Gamepad
from batocera_gow.runtime.diagnostics.emulators.input_route import InputRoute
from batocera_gow.runtime.diagnostics.emulators.launch import LauncherRuntime
from batocera_gow.runtime.diagnostics.emulators.legacy.chords import LegacyChords
from batocera_gow.runtime.diagnostics.emulators.legacy.default_context import (
    LegacyDefault,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.clock import Clock
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    ExitBudgets,
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.mrboom import MrBoomLifecycle
from batocera_gow.runtime.diagnostics.emulators.lifecycle.operations import (
    runtime_operations,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.transitions import (
    EmulatorLifecycle,
)
from batocera_gow.runtime.diagnostics.emulators.media import Media
from batocera_gow.runtime.diagnostics.emulators.metadata.identity import xemu_identity
from batocera_gow.runtime.diagnostics.emulators.observation import ProbeObservation
from batocera_gow.runtime.diagnostics.emulators.processes import Processes
from batocera_gow.runtime.diagnostics.emulators.records import record
from batocera_gow.runtime.diagnostics.emulators.source_logs.duckstation import (
    DuckstationLogs,
)
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.emulators.xenia.input import XeniaInput
from batocera_gow.runtime.diagnostics.emulators.xenia.session import XeniaRun
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.diagnostics.input.receiver.probe import Probe
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.media.catalog import EmulatorCase, emulator_case
from batocera_gow.runtime.emulators.source_logs import contain_duckstation_logs
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.integration_cases import NATIVE_REPLAY_RECORD
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.selection import LEGACY_SELECTION, ImageSelection
from batocera_gow.runtime.stock_contract import StockContract

if TYPE_CHECKING:
    from batocera_gow.runtime.emulators.media.models import MediaSelection
    from batocera_gow.runtime.emulators.output import PrivateOutput
    from batocera_gow.runtime.input.process_pins import OwnedProcess


class EmulatorProbe:
    """Own one stock launch, its synthetic pad and its pinned evidence lifecycle.

    Media roots and selection inputs are supplied by the inspected coordinator.
    Construction has no native side effects; ``close`` releases only resources
    this instance created, including after partial startup.
    """

    def __init__(  # noqa: PLR0913, PLR0915 - preserve independently configured native fixture inputs and owned observer state.
        self,
        directory: Path,
        control: str = "none",
        *,
        roms_view: Path = ROMS,
        catalog_path: Path = CATALOG,
        reproduction: Path = Path("/home/retro") / NATIVE_REPLAY_RECORD,
        reproduce_required: bool = False,
        case: str = "nes-fceumm",
        image_selection: ImageSelection = LEGACY_SELECTION,
        mrboom_display: str = "wayland",
    ) -> None:
        """Configure an owned attempt without importing stock native libraries."""
        require(control in CONTROLS, "Unknown emulator negative control")
        self.directory: Path
        self.control: str
        self.directory, self.control = directory, control
        self.case: EmulatorCase = emulator_case(case)
        self.stock: StockContract = StockContract(image_selection)
        require(
            mrboom_display in ("wayland", "x11"), "Unknown MrBoom display selection"
        )
        require(
            self.case.system == "mrboom" or mrboom_display == "wayland",
            "MrBoom display selection cannot change another system",
        )
        self.mrboom_display: str = mrboom_display
        if self.case.backend == "libretro":
            self.core_path: Path = Path(self.case.core_path)
            self.info_path: Path = Path(self.case.info_path)
        self.roms_view: Path
        self.catalog_path: Path
        self.reproduction: Path
        self.roms_view, self.catalog_path, self.reproduction = (
            roms_view,
            catalog_path,
            reproduction,
        )
        self.reproduce_required: bool = reproduce_required
        self.pad: NativePad | input_gamepad.SessionPad | None = None
        self.sdl: SDLAPI | None = None
        self.evdev: EvdevAPI
        self.definition: GamepadDefinition
        self.joystick: object | None = None
        self.pad_node: str
        self.pad_device: int
        self.pad_index: int
        self.pad_source: dict[str, object]
        self.guid: str
        self.bios_files: dict[str, tuple[str, str]]
        self.xemu_topology: dict[str, object] | None = None
        self.launcher: subprocess.Popen[bytes] | SourceLogLauncher | None = None
        self.launcher_output: PrivateOutput | None = None
        self.launcher_start: int | None = None
        self.emulator_termination: str | None = None
        self.termination_observed: bool = False
        self.emulator_fd: int | None = None
        self.duckstation_log_fd: int | None = None
        self.emulator_identity: ProcessIdentity | None = None
        self.emulator_pinned_at: float | None = None
        self.final_fd: int | None = None
        self.final_identity: tuple[int, int, str, str, int] | None = None
        self.final_event_fd: int | None = None
        self.final_event_identity: tuple[int, int, int] | None = None
        self.legacy_context_reader: Callable[[], object] | None = None
        self.legacy_default_context: dict[str, object] | None = None
        self.legacy_reset_receipt: dict[str, object] | None = None
        self.desktop: Desktop | None = None
        self.original_x11_window: int | None = None
        self.native_compositor: OwnedProcess | None = None
        self.selection: MediaSelection
        self.profile_mapping: str | None = None
        self.profile_seeded: bool = False
        self.forced: bool = False
        self.captures: dict[str, dict[str, object]] = {}
        self.integrity: Probe = Probe()
        self.process_observation_failure: dict[str, object] | None = None
        self.boundary: str = "startup"
        self.native_state: dict[str, object] | None = None
        self.xenia_phase: str = "fresh"
        self.xenia_sessions: list[dict[str, object]] = []
        self.result: dict[str, object] = {
            "schema": 1,
            "status": "failed",
            "case": self.case.identifier,
            "system": self.case.system,
            "backend": self.case.backend,
            "core": self.case.core,
            "assertions": ASSERTIONS,
            "negative_control": control,
            "renderer_requested": self.case.renderer or None,
            "image_selection": image_selection.record(),
            "native_device_consumption": {"status": "untested"},
            "errors": [],
            "captures": [],
        }
        self.media = Media(self)
        self.gamepad = Gamepad(self)
        self.xemu = Xemu(self)
        self.duckstation = Duckstation(self)
        self.duckstation_logs = DuckstationLogs(self)
        self.xenia_input = XeniaInput(self)
        self.launcher_runtime = LauncherRuntime(self)
        self.processes = Processes(self)
        self.input_route = InputRoute(self)
        self.legacy_default = LegacyDefault(self)
        self.legacy_chords = LegacyChords(self)
        self.chords = Chords(self)
        self.observation = ProbeObservation(self)
        self.display = Display(self)
        self.capture = Capture(self)
        self.publication = Publication(self)
        self.cleanup = Cleanup(self)
        self.xenia_run = XeniaRun(self)

    def pinned_emulator(self) -> ProcessIdentity:
        """Require a process identity previously bound to the owned pidfd."""
        if self.emulator_identity is None:
            message = "Pinned emulator identity missing"
            raise ProbeError(message)
        return self.emulator_identity

    def emulator_descriptor(self) -> int:
        """Borrow the owned pidfd, refusing an unpinned process."""
        if self.emulator_fd is None:
            message = "Pinned emulator descriptor missing"
            raise ProbeError(message)
        return self.emulator_fd

    def active_launcher(self) -> subprocess.Popen[bytes] | SourceLogLauncher:
        """Borrow the launcher created by this attempt, never find one by name."""
        if self.launcher is None:
            message = "Owned launcher missing"
            raise ProbeError(message)
        return self.launcher

    def active_sdl(self) -> SDLAPI:
        """Require stock SDL initialization before observing controller state."""
        if self.sdl is None:
            message = "Stock SDL observer missing"
            raise ProbeError(message)
        return self.sdl

    def active_pad(self) -> NativePad | input_gamepad.SessionPad:
        """Require the suite-owned uinput handle before writing events."""
        if self.pad is None:
            message = "Owned native gamepad missing"
            raise ProbeError(message)
        return self.pad

    def active_desktop(self) -> Desktop:
        """Borrow the authenticated display opened for this launch."""
        if self.desktop is None:
            message = "Owned authenticated display missing"
            raise ProbeError(message)
        return self.desktop

    def permission(self) -> None:
        """Require the coordinator lease before generating input."""
        input_permitted()

    def wait_permission(self) -> None:
        """Wait at most 120 seconds for native authorization."""
        deadline = time.monotonic() + 120
        while True:
            try:
                self.permission()
            except InterruptedError as error:
                if time.monotonic() >= deadline:
                    message = "Native inspection permission deadline expired"
                    raise DiagnosticError(message) from error
                time.sleep(0.05)
            else:
                return

    def _collect_resolution_then_launch(
        self, deadline: float, *, arguments: Sequence[str], clock: Clock
    ) -> None:
        """Use the same startup budget without aging the running v44 intro."""
        self.capture.retain_resolution_contract(deadline)
        if clock.now() >= deadline:
            message = "Emulator transition deadline expired"
            raise TransitionError(message)
        self.launcher_runtime.launch(arguments)

    def _prepare_backend(self) -> None:
        """Admit backend prerequisites before creating the native controller."""
        if self.case.backend == "duckstation":
            self.duckstation.duckstation_firmware()
            self.duckstation.prepare_duckstation_renderer()
        elif self.case.backend == "xemu":
            self.xemu.xemu_prerequisites()
            if not self.stock.legacy:
                self.display.open_desktop()
            self.result["backend_identity"] = xemu_identity(
                directory=self.directory,
                selection=self.stock.selection,
                native_desktop=self.desktop,
            )

    def run_emulator_lifecycle(self, lifecycle: EmulatorLifecycle) -> None:
        """Keep stock completion before any DuckStation-only terminal wait."""
        transition = lifecycle.run()
        self.result["transition"] = transition
        if self.stock.legacy and self.case.system == "mrboom":
            self.display.complete_legacy_mrboom_display(transition)
        deadline = lifecycle.exit_deadline
        if self.case.backend == "duckstation":
            transition["exit_deadline"] = deadline
        if not self.stock.legacy and self.case.backend in ("duckstation", "xemu"):
            self.result["stock_completion"] = self.chords.stock_completion_receipt()
        if self.case.backend == "duckstation":
            if deadline is None:
                message = "DuckStation exit deadline missing"
                raise ProbeError(message)
            self.duckstation_logs.finalize_duckstation_renderer(
                deadline=deadline, poll=lifecycle.budgets.poll
            )

    def run(self) -> None:
        """Execute stock launch and the observed shortcut-exit contract."""
        if self.case.backend == "duckstation":
            containment = contain_duckstation_logs(DUCKSTATION_SETTINGS.parent)
            publish_json(self.directory / "source-log-containment.json", containment)
            self.result["source_log_containment"] = containment
        self.wait_permission()
        package = "configgen" if self.stock.legacy else "batocera_launch"
        origin = importlib.util.find_spec(package)
        expected_package = Path(self.stock.package_root) / package
        require(
            origin is not None
            and origin.origin == str(expected_package / "__init__.py")
            and set(origin.submodule_search_locations or ()) == {str(expected_package)},
            "Selected stock launcher package origin differs",
        )
        paths = [
            Path(self.stock.launcher),
            Path(self.stock.launcher_source),
            *(Path(path) for path in self.case.inventory_paths(self.stock.selection)),
            *(Path(path) for path in self.stock.input_sources),
            Path("/usr/bin/udevadm"),
            Path(self.stock.sdl2),
            Path("/lib/libudev.so.1.6.3"),
            self.catalog_path,
        ]
        self.integrity.record_evidence(paths)
        self.boundary = "media-selection"
        if not self.media.select():
            return
        self.boundary = "emulator-startup"
        self._prepare_backend()
        arguments = self.gamepad.create_pad()
        if self.case.backend == "xenia-canary":
            self.xenia_run.run_xenia(arguments)
            return
        clock = Clock()
        before_output = self.capture.retain_resolution_contract
        if (
            self.case.system == "mrboom"
            and not self.stock.legacy
            and self.control == "none"
            and os.environ.get("GOW_PARENT_INPUT_CHECKPOINT") != "1"
        ):
            before_output = partial(
                self._collect_resolution_then_launch, arguments=arguments, clock=clock
            )
        else:
            self.launcher_runtime.launch(arguments)
        lifecycle = (
            MrBoomLifecycle(
                runtime=runtime_operations(self),
                clock=clock,
                selection=self.stock.selection,
                before_output=before_output,
            )
            if self.case.system == "mrboom"
            else EmulatorLifecycle(
                runtime=runtime_operations(self),
                clock=clock,
                budgets=ExitBudgets(),
            )
        )
        self.run_emulator_lifecycle(lifecycle)
        if self.case.backend != "libretro":
            display = record(record(self.result["transition"])["stock_launch_display"])
            del display["exact_core_loaded"]
            display["exact_backend_loaded"] = True
            self.result.pop("backend_display", None)
        require(
            record(self.result.get("chord", {})).get("pressed") is True
            and record(self.result.get("chord", {})).get("released") is True,
            "Native Guide+Start press/release evidence missing",
        )
        require(
            self.control == "none",
            "Negative control unexpectedly reached a passing transition",
        )
        self.result["captures"] = list(self.captures.values())
        self.result["status"] = "passed"

    def close(self) -> list[str]:
        """Close owned resources without counting forced teardown as exit."""
        failures = []
        try:
            self.chords.release_input()
        except (OSError, RuntimeError):
            failures.append("Owned input release failed")
        if self.result["status"] == "failed":
            try:
                if self.stock.legacy and self.case.backend == "xenia-canary":
                    self.capture.capture_legacy_xenia_failure()
                else:
                    self.result["failure_capture"] = self.capture.capture_image(
                        self.directory / "emulator-failure.png"
                    )
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                self.result["failure_capture"] = {
                    "status": "unavailable",
                    "checkpoint": "emulator-failure",
                }
        try:
            self.publication.retain_launcher_output()
        except (OSError, RuntimeError, ValueError, TypeError):
            failures.append("Private stock launcher retention failed")
        self.duckstation_logs.retain_partial_duckstation_log()
        self.cleanup.stop_owned_processes(failures)
        self.cleanup.close_process_observers(failures)
        try:
            if self.desktop is not None:
                self.desktop.close()
            if self.native_compositor is not None:
                self.native_compositor.close()
        except (OSError, RuntimeError):
            failures.append("Owned authenticated display close failed")
        self.cleanup.close_native_input(failures)
        self.cleanup.record_final_integrity(failures)
        self.result["captures"] = list(self.captures.values())
        self.result["cleanup"] = {
            "status": "failed" if failures else "passed",
            "errors": failures,
            "forced_emulator_teardown": self.forced,
        }
        if failures or self.forced:
            self.result["status"] = "failed"
        return failures
