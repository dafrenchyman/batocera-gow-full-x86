"""Run the shared stock receiver cases and finite native SDL diagnostics.

Only fixed-pad edges and closed lifecycle requests cross to the existing root
owner. The application never creates an input target or opens a creator FD.
"""

import importlib
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend.identity import (
    NATIVE_SELECTION,
    confined_process,
    native_status,
)
from batocera_gow.runtime.diagnostics.frontend.native_capture import capture_native
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    STATUS,
    CaseRow,
    ProbeError,
    file_identity,
    object_record,
    object_rows,
    require,
    sources,
)
from batocera_gow.runtime.diagnostics.input.receiver.legacy_source import EVMAPY
from batocera_gow.runtime.display.producer import ProducerMode, load_producer_mode
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.gamepad import SessionPad
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.resources import publish_json
from batocera_gow.runtime.session.labwc_services import reject_raw_input_access

from . import control, native_context, native_pointer
from .consumers import ConsumerDiagnostic
from .control import integer
from .probe import Probe
from .x11_receiver import Receiver


class NativeProbe(Probe):
    """Replace producer/display/context primitives, not the five scenario bodies."""

    def __init__(self) -> None:
        """Keep initialization free of native effects like the legacy probe."""
        super().__init__()
        self.consumer_diagnostic = ConsumerDiagnostic(
            owner=self,
            mode=None,
            backend="wayland",
            selection=NATIVE_SELECTION,
            finish_input=self.finish_consumer_input,
        )
        self.desktop: Desktop | None = None
        self.compositor: OwnedProcess | None = None
        self.mode: ProducerMode | None = None
        self.context_observation: dict[str, object] | None = None
        self.initial_context: dict[str, object] | None = None
        self.original_include_common = True
        self.generation_running = False
        self.pointer_trace: dict[str, object] | None = None
        self.pointer_arm_pending = False
        self.pointer_context: dict[str, object] | None = None
        self.result["requirements"] = [
            "Bound installed non-root cap-free/NNP receiver and renewable host lease",
            (
                "Root-owned fixed suite pad, stock generations and "
                "SAME sole-final LabWC route"
            ),
            (
                "Authenticated actual stock-Xwayland listener and "
                "immutable native capture geometry"
            ),
        ]
        self.result["limits"] = [
            (
                "Server-side synthetic controller observations do not prove "
                "physical client or Guide forwarding"
            ),
            (
                "Five-case source loss is graceful SIGTERM; named native "
                "eight-case destruction is a separate diagnostic"
            ),
            "Only the owned X11 receiver and two owned SDL windows are observed",
            (
                "Root evidence is independently collected and joined by the host, "
                "not accepted from app status"
            ),
        ]

    def stock_state(self) -> dict[str, object]:
        """Observe actual root stock generation/context state without file access."""
        return control.request({"command": "stock-state"})

    def status(self) -> dict[str, object]:
        """Retain the unchanged sole-final native admission predicate."""
        data = native_status(STATUS)
        require(data is not None, "Native sole-final admission status missing")
        return data if data is not None else {}

    def setup(self) -> None:
        """Authenticate the selected native session before fixed-pad construction."""
        destination = os.environ.get("GOW_INPUT_TRIAL_RESULTS")
        require(
            destination and Path(destination).is_absolute(),
            "Native results directory missing",
        )
        directory = Path(destination or "")
        require(directory.is_dir(), "Native results directory does not exist")
        self.output = directory / "transport-probe.json"
        require(
            not self.output.exists() and not self.output.is_symlink(),
            "Existing receiver report",
        )
        require(
            os.getuid() != 0 and Path("/.dockerenv").exists(),
            "Native receiver requires stock app identity",
        )
        self.record_evidence()
        credentials = object_record(self.result["app_credentials"])
        require(
            all(
                int(str(credentials[key]), 16) == 0
                for key in ("CapEff", "CapPrm", "CapAmb")
            )
            and credentials["NoNewPrivs"] == "1",
            "Native receiver is not cap-free/NNP",
        )
        try:
            reject_raw_input_access()
        except RuntimeError as error:
            raise ProbeError(str(error)) from error
        publish_json(
            directory / "startup.json",
            {"uid": os.getuid(), "gid": os.getgid(), "mode": "stock-receivers"},
        )
        self.wait_operator_gate(directory)
        status = self.status()
        self.source_records.extend(sources(status))
        compositor = OwnedProcess(integer(status["compositor_pid"]))
        self.compositor = compositor
        require(
            compositor.start == status["compositor_start"],
            "Native compositor start changed",
        )
        receiver_identity = confined_process(
            os.getpid(), uid=os.getuid(), gid=os.getgid(), ancestor=compositor.pid
        )
        self.consumer_diagnostic.consumer_result["receiver"] = receiver_identity
        self.result["native_receiver"] = receiver_identity
        self.desktop = Desktop(native_compositor=compositor)
        mode_file = os.environ.get("GOW_SESSION_MODE_FILE")
        require(mode_file, "Native immutable producer mode receipt missing")
        self.mode = load_producer_mode(Path(mode_file or ""))
        self.evdev = importlib.import_module("evdev")
        require(
            EVMAPY.is_dir()
            and not EVMAPY.is_symlink()
            and not list(EVMAPY.glob("*.json")),
            "Existing native controller configuration exceeds receiver ownership",
        )
        state = self.stock_state()
        require(
            state.get("shortcut") is None, "Preexisting stock generation is not owned"
        )
        self.save_initial_context(state)
        self.work = Path(tempfile.mkdtemp(prefix="gow-input-trial-", dir="/var/run"))
        self.work_identity = file_identity(self.work)
        self.receiver = Receiver(desktop=self.desktop)
        self.new_pad()
        self.start_evmapy()

    def new_pad(self) -> None:
        """Create the fixed root source and an app-owned stock-derived mapping."""
        require(self.pad is None, "Cannot replace live native pad")
        reply = control.request({"command": "suite-pad", "operation": "create"})
        self.pad = SessionPad(request=self.pad_request)
        source = object_record(reply["source"])
        self.source_records.append(source)
        node = source.get("node")
        require(
            isinstance(node, str) and Path(str(node)).parent == Path("/dev/input"),
            "Root suite pad lacks its actual event node",
        )
        self.pad_node = str(node)
        self.write_pad_configuration(Path(self.pad_node).name)

    def pad_request(self, value: Mapping[str, object]) -> dict[str, object]:
        # Arm inside the existing Guide write request. No separate readiness
        # handshake or observed input is required to send the original chord.
        """Send the fixed pad request while retaining pointer-arm observations."""
        return native_pointer.pad_request(self, value)

    def prepare_pointer_button(self) -> None:
        """Establish the owned pointer position before the unchanged click sequence."""
        return native_pointer.prepare_pointer_button(self)

    @staticmethod
    def observe_prepared_motion(
        *,
        receiver: Receiver,
        preparation: dict[str, object],
        position: tuple[int, int],
        deadline: float,
    ) -> None:
        """Observe the preparation movement without accepting unrelated input events."""
        return native_pointer.observe_prepared_motion(
            receiver=receiver,
            preparation=preparation,
            position=position,
            deadline=deadline,
        )

    def pointer_button(self, row: CaseRow) -> None:
        """Establish the pointer with motion before the unchanged stock click."""
        return native_pointer.pointer_button(self, row)

    @staticmethod
    def finish_pointer_observation(trace: dict[str, object]) -> None:
        """Finish the already armed pointer observation within its original deadline."""
        return native_pointer.finish_pointer_observation(trace)

    def start_evmapy(self) -> None:
        """Start existing root stock generation and qualify its real source/config."""
        require(not self.generation_running, "Native stock generation already active")
        control.stock_operation("start")
        self.generation_running = True
        shortcut = object_record(self.stock_state()["shortcut"])
        source = object_record(shortcut["source"])
        require(
            shortcut.get("phase") == "running" and shortcut.get("output") == "usable",
            "Native stock generation has no usable actual source",
        )
        self.source_records.append(source)
        sysname = source.get("sysname")
        require(isinstance(sysname, str), "Actual native shortcut sysname missing")
        self.shortcut_sysname = str(sysname)
        configuration = object_rows(shortcut.get("configuration"))
        require(
            self.pad_config is not None and len(configuration) == 1,
            "Native stock controller ownership is not exclusive",
        )
        config = configuration[0]
        if self.pad_config is not None:
            info = self.pad_config.lstat()
            require(
                config.get("name") == self.pad_config.name
                and config.get("device") == info.st_dev
                and config.get("inode") == info.st_ino
                and config.get("content")
                == self.pad_config.read_text(encoding="utf-8"),
                "Root stock configuration differs from owned controller mapping",
            )

    def stop_evmapy(self, *, graceful: bool = False) -> None:
        """Require actual root reaping/removal, not an application process echo."""
        if not self.generation_running:
            return
        response = control.stock_operation("stop")
        stopped = object_record(response.get("last_stop"))
        self.process_records.append(stopped)
        self.generation_running = False
        require(
            self.stock_state().get("shortcut") is None,
            "Native shortcut source remains active",
        )
        cleanup = object_record(stopped.get("cleanup"))
        require(
            all(
                cleanup.get(key) is True
                for key in (
                    "node_absent",
                    "sysfs_absent",
                    "metadata_absent",
                    "socket_absent",
                    "publication_absent",
                    "final_neutral",
                )
            ),
            "Native stock source cleanup incomplete",
        )
        if graceful:
            require(
                stopped.get("returncode") == 0 and stopped.get("forced_kill") is False,
                "Stock generation did not complete graceful SIGTERM cleanup",
            )

    def release_pad_configuration(self) -> None:
        """Let existing root clear enforce its actual generation ownership receipt."""
        control.stock_operation("clear")
        config = self.pad_config
        require(
            config is not None and not config.exists() and not config.is_symlink(),
            "Owned native stock configuration was not cleared",
        )
        if config is not None:
            del self.owned_files[config]
        self.pad_config = None

    def context_file(self, state: dict[str, object]) -> dict[str, object] | None:
        """Validate root-observed full context identity and exact encoded bytes."""
        return native_context.context_file(state)

    def persisted_value(self, observation: dict[str, object]) -> dict[str, object]:
        """Read stock44's saved context envelope without altering its pinned bytes."""
        return native_context.persisted_value(observation)

    def save_initial_context(self, state: dict[str, object]) -> None:
        """Pin the complete live baseline, including stock common-key resolution."""
        return native_context.save_initial_context(self, state)

    def require_context_ownership(self) -> None:
        """Reject in-place edits and foreign replacements before any SetContext."""
        return native_context.require_context_ownership(self)

    def remember_context(
        self, name: str, mappings: Mapping[str, str | list[str]]
    ) -> None:
        """Pin root-observed persisted bytes only after actual stock shortcuts agree."""
        return native_context.remember_context(
            self=self,
            name=name,
            mappings=mappings,
        )

    def restore_context(self) -> None:
        """Restore through the app stock API and independently observe actual reset."""
        return native_context.restore_context(self)

    def capture_case(self, name: str) -> dict[str, object]:
        """Use actual stock grim and the startup-owned immutable producer mode."""
        require(
            self.output is not None and self.mode is not None,
            "Native capture mode missing",
        )
        if self.output is None or self.mode is None:
            message = "Native capture destination missing"
            raise ProbeError(message)
        return capture_native(self.output.parent / (name + ".png"), self.mode)

    def run(self) -> None:
        """Run the unchanged five bodies, restore stock state, then destroy last."""
        super().run_receiver_cases()
        if self.selected_case is not None:
            self.result["native_transport"] = {
                "status": "not-run",
                "reason": "selected receiver scenario is not full transport acceptance",
            }
            return
        require(
            len(self.cases) == len(RECEIVER_CASES)
            and all(row["status"] == "passed" for row in self.cases),
            "Native eight requires all five receiver cases",
        )
        self.stop_evmapy()
        self.close_pad()
        self.release_pad_configuration()
        self.restore_context()
        failures = self.close_receiver()
        require(not failures, "Five-case receiver cleanup failed")
        self.new_pad()
        self.start_evmapy()
        self.consumer_diagnostic.mode = self.mode
        self.consumer_diagnostic.run_consumers()

    def close(self) -> None:
        """Retain independent input, display, pin and partial-evidence teardown."""
        failures: list[str] = []
        driver = self.consumer_diagnostic
        if driver.diagnostic_prepared and not driver.diagnostic_finished:
            try:
                control.request(
                    {"command": "transport-diagnostic", "operation": "abort"}
                )
                driver.diagnostic_finished = True
            except (OSError, ValueError, RuntimeError) as error:
                failures.append(str(error))
        super().close()
        for resource in (self.desktop, self.compositor):
            if resource is not None:
                try:
                    resource.close()
                except (OSError, RuntimeError) as error:
                    failures.append(str(error))
        self.desktop = None
        self.compositor = None
        if failures:
            cleanup = object_record(self.result["cleanup"])
            previous = cleanup.get("errors")
            cleanup["errors"] = (
                [str(error) for error in previous]
                if isinstance(previous, list)
                else ["Shared cleanup evidence missing"]
            ) + failures
            cleanup["status"] = "failed"
            self.result["cleanup"] = cleanup
            self.result["status"] = "failed"
        if self.selected_case is None and not driver.consumer_published:
            try:
                driver.publish_consumers()
            except (OSError, ValueError, RuntimeError) as error:
                self.errors.append("Consumer evidence publication: " + str(error))
                self.result["status"] = "failed"

    def finish_consumer_input(self) -> None:
        """Record root-owned diagnostic input retirement on the existing owner."""
        self.pad = None
        self.generation_running = False
