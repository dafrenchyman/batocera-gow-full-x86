"""Single-lifetime mutable context borrowed by diagnostic collaborators."""

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import batocera_gow.runtime.input.gamepad as input_gamepad
from batocera_gow.runtime.diagnostics.emulators.contracts.operations import (
    CaptureOperations,
    ChordsOperations,
    CleanupOperations,
    DisplayOperations,
    DuckstationLogsOperations,
    DuckstationOperations,
    GamepadOperations,
    InputRouteOperations,
    LauncherRuntimeOperations,
    LegacyChordsOperations,
    LegacyDefaultOperations,
    MediaOperations,
    ProbeObservationOperations,
    ProcessesOperations,
    PublicationOperations,
    XemuOperations,
    XeniaInputOperations,
    XeniaRunOperations,
)
from batocera_gow.runtime.diagnostics.emulators.gamepad.api import (
    SDLAPI,
    EvdevAPI,
    GamepadDefinition,
    NativePad,
)
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.probe import Probe
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.media.catalog import EmulatorCase
from batocera_gow.runtime.emulators.media.models import MediaSelection
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.stock_contract import StockContract


class ProbeContext(Protocol):
    """Borrow the original probe fields and operations without owning their lifetime."""

    directory: Path
    control: str
    case: EmulatorCase
    stock: StockContract
    mrboom_display: str
    roms_view: Path
    catalog_path: Path
    reproduction: Path
    reproduce_required: bool
    pad: NativePad | input_gamepad.SessionPad | None
    sdl: SDLAPI | None
    evdev: EvdevAPI
    definition: GamepadDefinition
    joystick: object | None
    pad_node: str
    pad_device: int
    pad_index: int
    pad_source: dict[str, object]
    guid: str
    bios_files: dict[str, tuple[str, str]]
    xemu_topology: dict[str, object] | None
    launcher: subprocess.Popen[bytes] | SourceLogLauncher | None
    launcher_output: PrivateOutput | None
    launcher_start: int | None
    emulator_termination: str | None
    termination_observed: bool
    emulator_fd: int | None
    duckstation_log_fd: int | None
    emulator_identity: ProcessIdentity | None
    emulator_pinned_at: float | None
    final_fd: int | None
    final_identity: tuple[int, int, str, str, int] | None
    final_event_fd: int | None
    final_event_identity: tuple[int, int, int] | None
    legacy_context_reader: Callable[[], object] | None
    legacy_default_context: dict[str, object] | None
    legacy_reset_receipt: dict[str, object] | None
    desktop: Desktop | None
    original_x11_window: int | None
    native_compositor: OwnedProcess | None
    selection: MediaSelection
    profile_mapping: str | None
    profile_seeded: bool
    forced: bool
    captures: dict[str, dict[str, object]]
    integrity: Probe
    process_observation_failure: dict[str, object] | None
    boundary: str
    native_state: dict[str, object] | None
    xenia_phase: str
    xenia_sessions: list[dict[str, object]]
    result: dict[str, object]
    core_path: Path
    info_path: Path

    @property
    def media(self) -> MediaOperations:
        """Borrow the existing media collaborator."""
        ...

    @property
    def gamepad(self) -> GamepadOperations:
        """Borrow the existing gamepad collaborator."""
        ...

    @property
    def xemu(self) -> XemuOperations:
        """Borrow the existing xemu collaborator."""
        ...

    @property
    def duckstation(self) -> DuckstationOperations:
        """Borrow the existing duckstation collaborator."""
        ...

    @property
    def duckstation_logs(self) -> DuckstationLogsOperations:
        """Borrow the existing duckstation logs collaborator."""
        ...

    @property
    def xenia_input(self) -> XeniaInputOperations:
        """Borrow the existing xenia input collaborator."""
        ...

    @property
    def launcher_runtime(self) -> LauncherRuntimeOperations:
        """Borrow the existing launcher runtime collaborator."""
        ...

    @property
    def processes(self) -> ProcessesOperations:
        """Borrow the existing processes collaborator."""
        ...

    @property
    def input_route(self) -> InputRouteOperations:
        """Borrow the existing input route collaborator."""
        ...

    @property
    def legacy_default(self) -> LegacyDefaultOperations:
        """Borrow the existing legacy default collaborator."""
        ...

    @property
    def legacy_chords(self) -> LegacyChordsOperations:
        """Borrow the existing legacy chords collaborator."""
        ...

    @property
    def chords(self) -> ChordsOperations:
        """Borrow the existing chords collaborator."""
        ...

    @property
    def observation(self) -> ProbeObservationOperations:
        """Borrow the existing observation collaborator."""
        ...

    @property
    def display(self) -> DisplayOperations:
        """Borrow the existing display collaborator."""
        ...

    @property
    def capture(self) -> CaptureOperations:
        """Borrow the existing capture collaborator."""
        ...

    @property
    def publication(self) -> PublicationOperations:
        """Borrow the existing publication collaborator."""
        ...

    @property
    def cleanup(self) -> CleanupOperations:
        """Borrow the existing cleanup collaborator."""
        ...

    @property
    def xenia_run(self) -> XeniaRunOperations:
        """Borrow the existing xenia run collaborator."""
        ...

    def pinned_emulator(self) -> ProcessIdentity:
        """Require a process identity previously bound to the owned pidfd."""
        ...

    def emulator_descriptor(self) -> int:
        """Borrow the owned pidfd, refusing an unpinned process."""
        ...

    def active_launcher(self) -> subprocess.Popen[bytes] | SourceLogLauncher:
        """Borrow the launcher created by this attempt, never find one by name."""
        ...

    def active_sdl(self) -> SDLAPI:
        """Require stock SDL initialization before observing controller state."""
        ...

    def active_pad(self) -> NativePad | input_gamepad.SessionPad:
        """Require the suite-owned uinput handle before writing events."""
        ...

    def active_desktop(self) -> Desktop:
        """Borrow the authenticated display opened for this launch."""
        ...

    def permission(self) -> None:
        """Require the coordinator lease before generating input."""
        ...
