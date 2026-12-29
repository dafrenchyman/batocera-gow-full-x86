"""Borrowed feature operations, independent of their concrete diagnostic owners."""

import configparser
import os
import subprocess
from collections.abc import Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol

from batocera_gow.runtime.diagnostics.emulators.gamepad.api import (
    EvdevAPI,
    GamepadDefinition,
)
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import Observation
from batocera_gow.runtime.diagnostics.emulators.lifecycle.mrboom import MrBoomCompletion
from batocera_gow.runtime.diagnostics.emulators.source_logs.launcher import (
    SourceLogLauncher,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.emulators.output import PrivateOutput
from batocera_gow.runtime.input.process_pins import OwnedProcess


class MediaOperations(Protocol):
    """Borrowed media operation contract."""

    def select(self) -> bool:
        """Select only after host effective-mount validation has opened the lease."""
        ...

    def selected_disc_access(self, backend_display: dict[str, object]) -> bool:
        """Observe the selected regular disc inode through the pinned process."""
        ...


class GamepadOperations(Protocol):
    """Borrowed gamepad operation contract."""

    def create_pad_source(
        self, *, evdev: EvdevAPI, definition: GamepadDefinition
    ) -> dict[str, object]:
        """Acquire one fixed source from the selected input owner."""
        ...

    def create_pad(self) -> list[str]:
        """Discover actual SDL identity and qualify each suite control before launch."""
        ...

    def discover_sdl_pad(
        self, definition: GamepadDefinition, observation: dict[str, object]
    ) -> tuple[str, str, list[int]]:
        """Pin native library provenance and the owned pad's actual SDL identity."""
        ...

    def qualify_controls(self) -> list[list[str | int]]:
        """Prove each owned uinput control reaches SDL and returns to neutral.

        Each press has a finally-release independent of lease validity. These
        observations qualify the suite device, not physical client forwarding.
        """
        ...

    def sdl_button(self, index: int, value: int) -> bool:
        """Observe one qualified SDL button."""
        ...

    def sdl_axis(self, index: int, *, neutral: bool = ...) -> bool:
        """Observe the suite axis at neutral or its qualification threshold."""
        ...

    def sdl_hat(self, value: int) -> bool:
        """Observe the suite hat bit mask."""
        ...


class XemuOperations(Protocol):
    """Borrowed xemu operation contract."""

    def xemu_settings(self) -> dict[str, object]:
        """Read bounded stock-generated TOML, never retain its private disc path."""
        ...

    def xemu_disc(self) -> Path:
        """Follow the selected disc through stock's ordinary ISO/squashfs route.

        For squashfs, require an actual read-only mount backed by that selected
        archive. Never mount, unpack, search another library or export paths.
        """
        ...

    def xemu_prerequisites(self) -> None:
        """Keep external firmware read-only and seed only the inspected owned home."""
        ...

    def xemu_consumption(self) -> bool:
        """Bind mapped SDL3, suite-pad FD and stock TOML/environment to this case."""
        ...


class DuckstationOperations(Protocol):
    """Borrowed duckstation operation contract."""

    def duckstation_firmware(self) -> None:
        """Observe stock-recognized operator BIOS files, not boot compatibility."""
        ...

    def prepare_duckstation_renderer(self) -> None:
        """Seed the undecorated PSX fixture and private observation in owned state."""
        ...

    def validate_duckstation_fixture(self) -> None:
        """Require selected renderer and the owned native fast-boot fixture."""
        ...

    def duckstation_settings(self) -> configparser.ConfigParser:
        """Read only stock-generated settings in this owned disposable home."""
        ...

    def duckstation_consumption(self) -> bool:
        """Bind the effective SDL mapping to the actual opened suite pad.

        A single observed joystick removes SDL player reassignment ambiguity.
        The configured index is labeled as such, not independently logged state.
        No RetroArch input drivers or final-keyboard FD are required by Qt.
        """
        ...


class DuckstationLogsOperations(Protocol):
    """Borrowed duckstation logs operation contract."""

    def duckstation_log_writer(self, pid: int, info: os.stat_result) -> bool:
        """Distinguish an actual writable log descriptor from this observer."""
        ...

    def duckstation_renderer(self) -> bool:
        """Bind the private log inode while alive.

        Buffered renderer records are deliberately not required at this barrier.
        """
        ...

    def natural_duckstation_settlement(
        self,
        *,
        launcher: SourceLogLauncher,
        first: dict[str, object],
        deadline: float | None,
        poll: float,
    ) -> dict[str, object] | None:
        """Join only the original reaper, with no signals or new exit budget."""
        ...

    def admit_duckstation_exit_sample(
        self, launcher: SourceLogLauncher, proof: dict[str, object]
    ) -> bool:
        """Admit only the original launcher's already sampled settlement."""
        ...

    def await_duckstation_exit_sample(self, proof: dict[str, object]) -> bool:
        """Wait only while the original supervisor can complete its report."""
        ...

    def publish_duckstation_source_log(self, descriptor: int, payload: bytes) -> None:
        """Retain the pinned bytes and timeline in the existing private receipt."""
        ...

    def duckstation_source_exit_evidence(
        self, launcher: SourceLogLauncher
    ) -> dict[str, object]:
        """Join an observed mapper to its wait without classifying the exit."""
        ...

    def duckstation_source_boundary(
        self, descriptor: int, *, allow_forced: bool = ...
    ) -> tuple[SourceLogLauncher, tuple[ProcessIdentity, int], dict[str, object]]:
        """Verify the original launcher, writer mount and pinned log descriptor."""
        ...

    def publish_duckstation_log_after_error(
        self, descriptor: int, payload: bytes, error: Exception
    ) -> None:
        """Keep a publication failure secondary to the original collection error."""
        ...

    def retain_refused_duckstation_log(
        self, descriptor: int, unsettled: dict[str, object]
    ) -> None:
        """Recheck containment and retain the partial bytes without waiting for EOF."""
        ...

    def finalize_duckstation_renderer(
        self, *, deadline: float | None = ..., poll: float = ...
    ) -> None:
        """Retain a checked partial sample or require timely terminal settlement."""
        ...

    def admit_duckstation_renderer(
        self, payload: bytes, pinned: ProcessIdentity
    ) -> None:
        """Require actual backend activation in the original settled log."""
        ...

    def retain_partial_duckstation_log(self) -> None:
        """Retain pinned bytes without reopening the acceptance checkpoint."""
        ...


class XeniaInputOperations(Protocol):
    """Borrowed xenia input operation contract."""

    def xenia_consumption(self) -> bool:
        """Bind stock SDL policy and prefix-owned Winebus readers, not guest input."""
        ...

    def xenia_wait(self, seconds: float) -> None:
        """Observe the same guest and lease during a finite sampling interval."""
        ...

    def xenia_live_environment(self) -> dict[str, str]:
        """Observe warm readiness and inherited stock/NVIDIA policy before input."""
        ...

    def xenia_input_sequence(self) -> None:
        """Apply the defined held A/left-X and Start sequence with neutral releases."""
        ...

    def finish_windows_observer(
        self,
        *,
        observer: subprocess.Popen[bytes],
        output: PrivateOutput,
        errors: PrivateOutput,
        complete_payload: bytes | None,
    ) -> None:
        """Stop the Windows observer, retain original output, then close readers."""
        ...

    def xenia_guest_input(self) -> None:
        """Sample real Windows input and retain independent before/action captures.

        Captures need a separate title/response review. Pixel differences never
        become input or guest-success evidence by themselves.
        """
        ...


class LauncherRuntimeOperations(Protocol):
    """Borrowed launcher runtime operation contract."""

    def validate_launch_selection(self) -> None:
        """Revalidate the selected media immediately before the stock launch."""
        ...

    def validate_source_log_before_launch(self) -> None:
        """Recheck the private bounded writer mount before stock creation."""
        ...

    def launcher_configuration(self) -> tuple[list[str], dict[str, str] | None]:
        """Apply only the selected backend's existing launcher configuration."""
        ...

    def launch(self, arguments: Sequence[str]) -> None:
        """Start the owned stock launcher after validating media identity."""
        ...

    def record_direct_launcher(
        self,
        *,
        launcher: subprocess.Popen[bytes],
        operation: dict[str, object],
        lookup_control: bool,
    ) -> None:
        """Bind an early refusal even if the owned, unreaped child is a zombie."""
        ...

    def wait_for_stock_lookup_refusal(self, started: float) -> None:
        """Observe the owned launcher's natural lookup exit before cleanup."""
        ...

    def observe_source_log_launcher(self) -> dict[str, object]:
        """Bind only the original stock child reported on the private channel."""
        ...

    def validate_emulator_command(self, path: Path) -> None:
        """Require stock backend argv before accepting a candidate child process."""
        ...


class ProcessesOperations(Protocol):
    """Borrowed processes operation contract."""

    def record_backend_identity(self) -> None:
        """Publish stock binary and core identities only after process pinning."""
        ...

    def pin_emulator_descriptor(
        self, path: Path, pid: int, parent: int, start: int
    ) -> None:
        """Transfer one verified emulator pidfd, closing it on admission failure."""
        ...

    def retain_duckstation_actor(
        self, *, pid: int, parent: int, descriptor: int
    ) -> None:
        """Bind the provider receipt to the same live stock launcher pidfd."""
        ...

    def record_xenia_candidate(self, path: Path, stage: str) -> None:
        """Retain bounded predicate resamples, never alternate admission authority."""
        ...

    def selected_process_candidate(self, path: Path) -> bool:
        """Match the selected guest or stock ELF before pinning its launcher route."""
        ...

    def duckstation_candidate(self, path: Path) -> bool:
        """Match argv and executable on one live discovery candidate."""
        ...

    def pin_emulator(self) -> None:
        """Pin the stock ELF child with expected command and start ticks."""
        ...

    def record_process_failure(
        self,
        role: str,
        pid: int,
        expected_start: int | None,
        descriptor: int | None,
        error: OSError | ProbeError,
    ) -> None:
        """Attribute a failed process read without retaining exception or comm text.

        These best-effort numeric/state samples diagnose a failed observation.
        They neither replace the original error nor authorize an exit result.

        Args:
        role: Fixed emulator or final-source attribution.
        pid: Numeric process whose operation raised.
        expected_start: Previously pinned procfs start ticks, when available.
        descriptor: Borrowed pidfd for that original process, when pinned.
        error: Original failure, retaining numeric errno only for OS errors.
        """
        ...


class InputRouteOperations(Protocol):
    """Borrowed input route operation contract."""

    def input_status(self) -> dict[str, object] | None:
        """Read the selected final route without treating native input as XTEST."""
        ...

    def stock_context(self) -> dict[str, object]:
        """Read actual service context, never grant the app access to root state."""
        ...

    def shortcut_sources(self) -> list[dict[str, object]]:
        """Observe the selected ordinary stock generation, not API injection."""
        ...

    def pin_final(self, ready: dict[str, object] | None) -> int:
        """Keep the approved stock final source alive and identical across the case."""
        ...

    def legacy_final_reader(self) -> int:
        """Retain an evdev reader separately from the final creator's pidfd."""
        ...

    def retroarch_mapping(self) -> tuple[dict[str, str], dict[str, str]]:
        """Validate actual stock-generated suite bindings and native input drivers."""
        ...

    def native_consumption(self) -> bool:
        """Require generated mapping, stock context, udev and opened device nodes."""
        ...

    def record_native_final_route(self, *, require_discovery: bool) -> None:
        """Observe the same final and production discovery, never register a target."""
        ...


class LegacyDefaultOperations(Protocol):
    """Borrowed legacy default operation contract."""

    def prepare_legacy_default_context(self) -> None:
        """Capture unchanged43 default files without claiming live daemon state."""
        ...

    def legacy_reset_sender(
        self, argv: Sequence[str]
    ) -> AbstractContextManager[
        tuple[subprocess.Popen[bytes], OwnedProcess, dict[str, object]]
    ]:
        """Pin one unchanged stock reset child and close it on every outcome."""
        ...

    def sample_legacy_default_reader(
        self,
        partial: dict[str, object],
        helper: subprocess.Popen[bytes],
        pin: OwnedProcess,
        deadline: float,
    ) -> None:
        """Retain at most three instant snapshots inside the original challenge."""
        ...

    def legacy_live_default_check(self) -> dict[str, object]:
        """After original return, observe live stock menu-to-SPACE on SAME final."""
        ...


class LegacyChordsOperations(Protocol):
    """Borrowed legacy chords operation contract."""

    def legacy_menu_modifier_seconds(self) -> float:
        """Use the original RetroArch actor's selected hotkey block policy."""
        ...

    def legacy_press_chord(
        self, guide: int, button: int, *, modifier_seconds: float
    ) -> None:
        """Send an ordinary owned-pad chord and release it even on revocation."""
        ...

    def legacy_stock_chord(self, action: str) -> dict[str, object]:
        """Observe ordinary43 Guide edges and exact output from the pinned final."""
        ...

    def observe_legacy_mapper_before_chord(self, launcher: SourceLogLauncher) -> None:
        """Identify the actual stock mapper without retaining its arguments."""
        ...


class ChordsOperations(Protocol):
    """Borrowed chords operation contract."""

    def stock_chord(self, action: str) -> dict[str, object]:
        """Require observed ordinary Guide edges at the unchanged final keyboard."""
        ...

    def menu(self) -> bool:
        """Toggle real QuickMenu only through the ordinary Guide+B source route."""
        ...

    def require_original_emulator(self) -> None:
        """Refuse replacement processes before original-window disappearance proof."""
        ...

    def completion(self) -> MrBoomCompletion:
        """Observe disappearance and live default reset without manufacturing either."""
        ...

    def guide_start(self) -> bool:
        """Return true only after native Guide+Start press and release complete."""
        ...

    def release_input(self) -> None:
        """Release owned controls even when permission is revoked."""
        ...

    def stock_completion_receipt(self) -> dict[str, object]:
        """Select synchronous43 return or independently dispatched44 completion."""
        ...


class ProbeObservationOperations(Protocol):
    """Borrowed observation operation contract."""

    def observe_production_emulator(self) -> None:
        """Require ordinary lifecycle tick to have independently selected this actor."""
        ...

    def observe_launch_failure(self, launcher_code: int | None) -> None:
        """Snapshot optional pre-chord diagnostics once, before reader cleanup.

        No emulator identity is needed. Unavailable or unrecognized logs cannot
        change acceptance, and later observations cannot replace this snapshot
        after the existing private reader clears its bytes.
        """
        ...

    def observe_startup_failure(self) -> None:
        """Freeze DuckStation's optional pre-chord diagnostic after known failure.

        A dead pinned pidfd or a completed owned launcher permits one 250 ms
        settle through the existing reader. Ordinary live startup never waits.
        Completed launchers share the existing exception diagnostic's settle.
        Snapshot bytes are reduced and discarded even without EOF; subsequent
        output and reader cleanup cannot replace this observation.
        """
        ...

    def observe_termination(
        self, launcher_code: int | None, *, supervision: dict[str, object] | None = ...
    ) -> None:
        """Freeze the first original exits before reading optional console output."""
        ...

    def observe_pinned_lifetime(self, pinned: ProcessIdentity) -> bool:
        """Keep pidfd and start identity authoritative through main-thread exit."""
        ...

    def launch_rendered_content(self) -> bool:
        """Sample pixels only when an existing checkpoint does not supply proof."""
        ...

    def first_use_at_owned_window(
        self, pinned: ProcessIdentity, active: int | None
    ) -> None:
        """Join the guest's initialized Wine connection before opening a client."""
        ...

    def observe_launch_output(
        self, pinned: ProcessIdentity, active: int | None, *, ready: bool
    ) -> tuple[bool, bool, int | None]:
        """Require backend, native-device and window evidence before pixel proof."""
        ...

    def launcher_code(self, supervision: dict[str, object] | None) -> int | None:
        """Read the unmodified stock status independently of descendant settlement."""
        ...

    def observe(self) -> Observation:
        """Sample pinned process, native consumption and render assertions."""
        ...


class DisplayOperations(Protocol):
    """Borrowed display operation contract."""

    def legacy_xenia_window(self) -> dict[str, object] | None:
        """Read and retain only the original live owned Xenia render window."""
        ...

    def duckstation_display(self, pinned: ProcessIdentity) -> int | None:
        """Require the pinned client's actual Qt platform plugin and active surface."""
        ...

    def xemu_display(self, pinned: ProcessIdentity) -> int | None:
        """Corroborate a pinned stock actor with exact native surface state.

        Foreign-toplevel cannot join a surface to a PID or expose modal/transient
        ancestry. The actor and authenticated compositor remain independently
        pinned; no X11/nonmodal assertion is inferred from the native title.
        """
        ...

    def standalone_output(self) -> bool:
        """Combine selected-disc access and backend render-window observations."""
        ...

    def open_desktop(self) -> None:
        """Retain the authenticated native listener with its X11 connection."""
        ...

    def native_windows(self, *, active: bool, fullscreen: bool = ...) -> list[str]:
        """Read real stock toplevels; protocol metadata does not provide a PID join."""
        ...

    def live_gl_context(self) -> str | None:
        """Reduce only actually available live stock output to one GL route."""
        ...

    def x11_stock_display(
        self, pinned: ProcessIdentity, mode: ProducerMode, context: str | None
    ) -> int | None:
        """Join the original authenticated X11 stock window and selected geometry."""
        ...

    def native_display(self, pinned: ProcessIdentity) -> int | None:
        """Corroborate real backend, pinned core and active stock application."""
        ...

    def complete_legacy_mrboom_display(self, transition: dict[str, object]) -> None:
        """Validate buffered GL evidence only after genuine stock completion.

        This annotates the retained live-window observation with the actual
        context reported after exit, never a requested configuration value.
        Missing, truncated, ambiguous or unsupported output refuses success.
        """
        ...


class CaptureOperations(Protocol):
    """Borrowed capture operation contract."""

    def capture_image(self, path: Path) -> dict[str, object]:
        """Use the selected real compositor capture and its immutable geometry."""
        ...

    def checkpoint(self, name: str) -> dict[str, object]:
        """Capture one barrier, requiring nonblank pre-exit pixels."""
        ...

    def parent_input_checkpoint(self) -> None:
        """Pause only the explicit owned input regression at its real title frame.

        The normal native qualifier never enables this rendezvous. The test
        briefly gives an independently owned receiver focus while this original
        stock emulator, controller, shortcut generation and final stay alive.
        Existing menu/exit and launcher deadlines start after focus is returned.
        """
        ...

    def capture_legacy_xenia_failure(self) -> None:
        """Diagnose the original failed43 window before ordinary forced teardown."""
        ...

    def retain_resolution_contract(self, deadline: float) -> None:
        """Retain required MrBoom mode evidence within its normal render budget."""
        ...


class PublicationOperations(Protocol):
    """Borrowed publication operation contract."""

    def retain_boundary(self, name: str) -> None:
        """Publish one private incomplete observation before final-report cleanup.

        Fixed exclusive names bound retention even if native code exits without
        unwinding Python. These snapshots cannot satisfy the final assertion.
        """
        ...

    def retain_launcher_output(self, *, settled: bool = ...) -> None:
        """Keep immutable pre-teardown bytes separate from final reader settlement."""
        ...


class CleanupOperations(Protocol):
    """Borrowed cleanup operation contract."""

    def stop_owned_processes(self, failures: list[str]) -> None:
        """Stop only the pinned emulator and this probe's launcher during teardown."""
        ...

    def stop_launcher(self, failures: list[str]) -> None:
        """Stop the stock child or ask the test-only reaper to clean its scope."""
        ...

    def close_launcher_output(self, failures: list[str]) -> None:
        """Retain final launcher settlement before closing its private reader."""
        ...

    def close_process_observers(self, failures: list[str]) -> None:
        """Close private launcher bytes and owned process or log descriptors."""
        ...

    def close_native_input(self, failures: list[str]) -> None:
        """Retire the SDL reader before destroying its owned uinput controller."""
        ...

    def record_final_integrity(self, failures: list[str]) -> None:
        """Record unchanged suite profile and stock binaries after owned teardown."""
        ...


class XeniaRunOperations(Protocol):
    """Borrowed xenia run operation contract."""

    def run_xenia(self, arguments: Sequence[str]) -> None:
        """Require fresh and independently cold launches in this same owned prefix."""
        ...

    def xenia_first_use(self) -> None:
        """Run the owned helper with early bounded readers inside its ten seconds."""
        ...
