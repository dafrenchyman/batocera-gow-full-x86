"""One receiver scenario, source, context and cleanup owner."""

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.frontend.capture import (
    capture_checkpoint,
    publish_selected_log,
)
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.gamepad import SessionPad
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.resources import publish_json

from . import context, legacy_source, preparation, scenarios
from .evidence import (
    CaseRow,
    FileIdentity,
    Gamepad,
    ProbeError,
    ScenarioEvidence,
    file_identity,
    receiver_result,
    remove_owned,
    require,
)
from .x11_receiver import Receiver

if TYPE_CHECKING:
    from types import ModuleType

    from batocera_gow.runtime.input.process_pins import OwnedProcess


class Probe:
    """Own a disposable receiver, stock evmapy child and synthetic gamepad."""

    def __init__(self) -> None:
        """Initialize evidence without creating input, processes or files."""
        self.cases: list[CaseRow] = []
        self.errors: list[str] = []
        self.source_records: list[dict[str, object]] = []
        self.process_records: list[dict[str, object]] = []
        self.context_barriers: list[dict[str, object]] = []
        self.context_failures: list[dict[str, object]] = []
        self.stock_evidence: dict[str, object] | None = None
        self.stock_baseline: dict[str, bytes] = {}
        self.result: dict[str, object] = receiver_result(
            cases=self.cases,
            errors=self.errors,
            source_records=self.source_records,
            process_records=self.process_records,
            context_barriers=self.context_barriers,
            context_failures=self.context_failures,
        )
        self.work: Path | None = None
        self.work_identity: FileIdentity | None = None
        self.receiver: Receiver | None = None
        self.pad: Gamepad | SessionPad | None = None
        self.evmapy: subprocess.Popen[bytes] | None = None
        self.owned_files: dict[Path, FileIdentity] = {}
        self.original_context: dict[str, object] | None = None
        self.context_saved: bool = False
        self.context_changed: bool = False
        self.context_identity: FileIdentity | None = None
        self.context_bytes: bytes | None = None
        self.canary: int = 0
        self.evdev: ModuleType | None = None
        self.output: Path | None = None
        self.stock_paths: list[Path] = []
        self.pad_config: Path | None = None
        self.pad_node: str = ""
        self.shortcut_sysname: str = ""
        self.selected_case: str | None = None
        self.receiver_ancestor: OwnedProcess | None = None

    def active_receiver(self) -> Receiver:
        """Borrow the receiver only after successful initialization."""
        if self.receiver is None:
            message = "receiver is not initialized"
            raise ProbeError(message)
        return self.receiver

    def active_pad(self) -> Gamepad | SessionPad:
        """Borrow the currently owned pad without transferring its lifetime."""
        if self.pad is None:
            message = "gamepad is not initialized"
            raise ProbeError(message)
        return self.pad

    def work_directory(self) -> Path:
        """Require the private scratch directory before issuing stock commands."""
        if self.work is None:
            message = "private probe directory is not initialized"
            raise ProbeError(message)
        require(
            file_identity(self.work) == self.work_identity, "scratch identity changed"
        )
        return self.work

    def code(self, name: str) -> int:
        """Validate a named event constant from the actual stock evdev package."""
        if self.evdev is None:
            message = "stock evdev is not initialized"
            raise ProbeError(message)
        value: object = getattr(self.evdev.ecodes, name, None)
        if not isinstance(value, int):
            message = "stock evdev event code is not an integer"
            raise ProbeError(message)
        return value

    def record_evidence(self, extra_paths: Iterable[Path] = ()) -> None:
        """Record app credentials and selected stock inputs used by the case.

        Args:
            extra_paths: Additional stock files used by the selected native case.
        """
        return preparation.record_evidence(self, extra_paths)

    def record_final_stock(self) -> None:
        """Compare the observed stock inputs directly after diagnostic cleanup."""
        return preparation.record_final_stock(self)

    def status(self) -> dict[str, object]:
        """Read a safe supervisor status and validate its record-array boundary."""
        return preparation.status()

    def command(self, args: Sequence[str]) -> None:
        """Run a bounded stock command, retaining private output only on failure."""
        return context.command(args)

    def remember(self, path: Path) -> None:
        """Pin an entry allocated by this probe before later cleanup."""
        self.owned_files[path] = file_identity(path)

    def setup(self) -> None:
        """Validate isolation and the operator gate before allocating input."""
        return preparation.setup(self)

    def wait_operator_gate(self, directory: Path) -> None:
        """Require the owned inspection gate before allowing any synthetic input."""
        return preparation.wait_operator_gate(self, directory)

    def new_pad(self) -> None:
        """Create and pin only this session's stock-compatible synthetic pad."""
        return legacy_source.new_pad(self)

    def write_pad_configuration(self, event_name: str) -> None:
        """Publish one exclusive controller mapping derived from stock actions."""
        return legacy_source.write_pad_configuration(self, event_name)

    def control_list(self) -> list[dict[str, object]] | None:
        """Query only the trial's stock evmapy through a private reply socket."""
        return legacy_source.control_list(self)

    def start_evmapy(self) -> None:
        """Own one stock daemon and qualify its actual controller subscription."""
        return legacy_source.start_evmapy(self)
        # Public context changes signal the already-running stock daemon. The
        # receiver canary below confirms both its reload and shortcut subscription.

    def remember_evmapy_entries(self) -> None:
        """Pin residual child allocations, including after partial startup failure.

        Startup has already refused all existing entries. Only app-owned regular
        readiness files and Unix sockets are eligible, never symlinks or foreign
        replacements of an entry that was already recorded.
        """
        return legacy_source.remember_evmapy_entries(self)

    def stop_evmapy(self, *, graceful: bool = False) -> None:
        """Reap only the owned child and remove its still-matching runtime entries."""
        return legacy_source.stop_evmapy(self, graceful=graceful)

    def combo(self, button: int, *, pressed: bool) -> None:
        """Press Guide first, release it last, and commit one ordered frame."""
        event_type = self.code("EV_KEY")
        guide = self.code("BTN_MODE")
        if pressed:
            input_permitted()
            self.active_pad().write(event_type, guide, 1)
            self.active_pad().write(event_type, button, 1)
        else:
            self.active_pad().write(event_type, button, 0)
            self.active_pad().write(event_type, guide, 0)
        self.active_pad().syn()

    def remember_command_failure(
        self,
        name: str,
        mappings: Mapping[str, str | list[str]],
        command_error: BaseException,
    ) -> None:
        """Retain a failed command before observing any partial owned-state change."""
        return context.remember_command_failure(
            self=self,
            name=name,
            mappings=mappings,
            command_error=command_error,
        )

    def context(self, name: str, mappings: Mapping[str, str | list[str]]) -> None:
        """Change only the trial's context and observe stock reload via a canary."""
        return context.context(
            self=self,
            name=name,
            mappings=mappings,
        )

    def case(
        self,
        name: str,
        expected: Mapping[str, object],
        function: Callable[[CaseRow], None],
    ) -> CaseRow | None:
        """Run a selected scenario; unselected cases allocate no case resources."""
        if self.selected_case is not None and name != self.selected_case:
            return None
        row: CaseRow = {
            "name": name,
            "status": "failed",
            "expected": expected,
            "events": [],
        }
        self.cases.append(row)
        try:
            require(self.active_receiver().focused(), "receiver lost focus")
            self.active_receiver().collect(0.05)
            self.active_receiver().origin = time.monotonic()
            function(row)
            require(
                not self.active_receiver().unknown,
                "unexpected receiver input; identities were not recorded",
            )
            if os.environ.get("GOW_NATIVE_RESULTS"):
                row["capture"] = self.capture_case(name)
            row["status"] = "passed"
        except InterruptedError:
            raise
        except (
            ProbeError,
            DiagnosticError,
            OSError,
            ValueError,
            subprocess.SubprocessError,
        ) as error:
            row["error"] = str(error)
        return row

    def capture_case(self, name: str) -> dict[str, object]:
        """Capture only a named scenario into the initialized output directory."""
        if self.output is None:
            message = "probe output directory is not initialized"
            raise ProbeError(message)
        return capture_checkpoint(self.output.parent / (name + ".png"))

    def capture_failure(self) -> dict[str, object]:
        """Capture failure through the same selected backend as scenario images."""
        return self.capture_case("receiver-failure")

    def held_chord(
        self,
        row: ScenarioEvidence,
        chord: Sequence[str],
        *,
        button: int | None = None,
        pointer: bool = False,
    ) -> None:
        """Require exact key ordering and held duration, then prove full release."""
        return scenarios.held_chord(
            self=self,
            row=row,
            chord=chord,
            button=button,
            pointer=pointer,
        )

    def prepare_pointer_button(self) -> None:
        """Establish the owned pointer position before the unchanged click sequence."""
        self.active_receiver().reset_pointer()

    def pointer_button(self, row: CaseRow) -> None:
        """Require a single held BTN_LEFT click with no shortcut-key leakage."""
        return scenarios.pointer_button(self, row)

    def loss_and_recreation(self, row: CaseRow) -> None:
        """Prove graceful source loss releases held keys and first reuse works."""
        return scenarios.loss_and_recreation(self, row)

    def release_pad_configuration(self) -> None:
        """Remove only the still-owned mapping after the pad has disappeared."""
        return legacy_source.release_pad_configuration(self)

    def command_release(self, row: CaseRow, counter: Path) -> None:
        """Observe command-on-release twice, including graceful shortcut loss."""
        return scenarios.command_release(
            self=self,
            row=row,
            counter=counter,
        )

    def run_receiver_cases(self) -> None:
        """Execute the five shared stock receiver scenarios before destruction."""
        return scenarios.run_receiver_cases(self)

    def run(self) -> None:
        """Restore the five-case source and context before the bound legacy eight."""
        self.run_receiver_cases()
        if self.selected_case is not None:
            self.result["native_transport"] = {
                "status": "not-run",
                "reason": "selected receiver scenario is not full transport acceptance",
            }
            return
        require(
            len(self.cases) == len(RECEIVER_CASES)
            and all(row["status"] == "passed" for row in self.cases),
            "Legacy eight requires all five receiver cases",
        )
        for name in ("BTN_MODE", "BTN_START", "BTN_SOUTH", "BTN_EAST", "BTN_NORTH"):
            self.active_pad().write(self.code("EV_KEY"), self.code(name), 0)
        self.active_pad().syn()
        self.active_receiver().collect(0.1)
        require(not self.active_receiver().held(), "Five-case receiver is not neutral")
        self.stop_evmapy()
        self.close_pad()
        self.release_pad_configuration()
        self.restore_context()
        failures = self.close_receiver()
        require(not failures, "Five-case receiver cleanup failed")

    def close(self) -> None:
        """Attempt every owned teardown even if a preceding cleanup step fails."""
        failures: list[str] = []
        for action in (
            self.stop_evmapy,
            self.close_pad,
            self.restore_context,
            self.record_final_stock,
        ):
            try:
                action()
            except (
                ProbeError,
                OSError,
                ValueError,
                subprocess.SubprocessError,
            ) as error:
                failures.append(str(error))
        for path, identity in list(self.owned_files.items()):
            try:
                remove_owned(path, identity)
                del self.owned_files[path]
            except (ProbeError, OSError) as error:
                failures.append(str(error))
        failures.extend(self.close_legacy_resources())
        failures.extend(self.close_receiver())
        if self.work is not None:
            try:
                self.remove_work_directory()
            except (ProbeError, OSError) as error:
                failures.append(str(error))
        self.result["cleanup"] = {
            "status": "failed" if failures else "passed",
            "errors": failures,
        }
        if failures:
            self.result["status"] = "failed"

    def close_legacy_resources(self) -> list[str]:
        """Release the legacy ancestor pin without borrowing the dead display."""
        failures: list[str] = []
        ancestor, self.receiver_ancestor = self.receiver_ancestor, None
        if ancestor is not None:
            try:
                ancestor.close()
            except (OSError, RuntimeError) as error:
                failures.append(str(error))
        return failures

    def close_receiver(self) -> list[str]:
        """Always close the owned display, including after held-state query failure."""
        receiver = self.receiver
        if receiver is None:
            return []
        failures: list[str] = []
        try:
            held = receiver.held()
            self.result["held_keys_at_cleanup"] = held
            if held:
                failures.append("diagnostic keys still held at receiver cleanup")
        except (ProbeError, OSError) as error:
            failures.append(str(error))
        finally:
            try:
                receiver.close()
                self.receiver = None
            except (ProbeError, OSError) as error:
                failures.append(str(error))
        return failures

    def remove_work_directory(self) -> None:
        """Remove only an unchanged empty scratch directory, never unknown contents."""
        if self.work is None:
            return
        require(
            file_identity(self.work) == self.work_identity,
            "refusing cleanup of replaced scratch directory",
        )
        self.work.rmdir()
        self.work = None

    def close_pad(self) -> None:
        """Destroy only the currently owned synthetic device, if allocated."""
        if self.pad is not None:
            self.active_pad().close()
            self.pad = None

    def context_actions(
        self, mappings: Mapping[str, object]
    ) -> dict[str, str | int | list[int]]:
        """Resolve aliases through the same stock evdev codes as hotkeygen.

        Stock treats lists as ordered event codes and KEY_ scalar strings as
        single codes. Every other scalar string is an unchanged shell command.
        """
        return context.context_actions(self, mappings)

    def remember_context(
        self, name: str, mappings: Mapping[str, str | list[str]]
    ) -> None:
        """Pin the requested stock shortcuts, retaining exact written bytes/inode."""
        return context.remember_context(
            self=self,
            name=name,
            mappings=mappings,
        )

    def require_context_ownership(self) -> None:
        """Refuse foreign replacement or in-place edits of the saved context."""
        return context.require_context_ownership(self)

    def restore_context(self) -> None:
        """Restore saved stock shortcuts only while the context is still owned."""
        return context.restore_context(self)

    def publish(self) -> bool:
        """Publish one private report without replacing existing evidence."""
        if self.output is None:
            destination = os.environ.get("GOW_INPUT_TRIAL_RESULTS")
            if (
                destination
                and Path(destination).is_absolute()
                and Path(destination).is_dir()
            ):
                self.output = Path(destination) / "transport-probe.json"
        if self.output is None:
            sys.stderr.write(json.dumps(self.result, sort_keys=True) + "\n")
            return False
        try:
            if os.environ.get("GOW_NATIVE_RESULTS"):
                publish_selected_log(
                    self.output.parent,
                    [row["name"] + ": " + row["status"] for row in self.cases]
                    + self.errors,
                )
            publish_json(self.output, self.result)
        except OSError as error:
            sys.stderr.write(
                "cannot publish transport diagnostic: " + str(error) + "\n"
            )
            return False
        else:
            return True
