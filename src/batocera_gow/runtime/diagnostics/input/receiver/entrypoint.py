r"""Disposable stock receiver diagnostics selected by immutable image metadata.

Invoke through the input-transport supervisor and unchanged entrypoint, never
through docker exec. GOW_INPUT_TRIAL_RESULTS names the writable results mount.
The command publishes transport-probe.json and exits 1 if any assertion fails.
Legacy43 restores the five-case context and replaces its app-owned producer before
the bound eight-phase diagnostic with two authenticated X11 consumer roles.
Selected44 retains its root suite pad, stock generations and native/X11 consumers.
Its app receives no input creation FD.
Neither route changes stock code or proves physical Moonlight controller input.

Set GOW_INPUT_TRIAL_RESULTS and an absolute GOW_INPUT_TRIAL_GATE path in that
directory. The operator creates the gate only after inspecting container
isolation, capabilities, image and mounts. Launch with:
    python3 /opt/gow-full-x86/startup.py -- \
        /opt/gow-full-x86/entrypoint.sh python3 \
        /opt/gow-full-x86/transport_probe.py

Set GOW_INPUT_TRIAL_CASE to one name in RECEIVER_CASES to run that assertion
alone. Unselected assertions are reported in not_run_cases, never as passes.


The fixed installed launcher dispatches here after immutable image selection.
Receiver lifetime and stock scenario operations have separate defining owners.
"""

import os
import signal
import subprocess
from types import FrameType

from batocera_gow.runtime.diagnostics.frontend.identity import confined_process
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.process_pins import OwnedProcess
from batocera_gow.runtime.integration_cases import RECEIVER_CASES
from batocera_gow.runtime.resources import RUNTIME_ROOT
from batocera_gow.runtime.selection import ImageSelection

from .evidence import ProbeError, require
from .probe import Probe


def run_legacy_consumers(probe: Probe, selection: ImageSelection) -> None:
    """Join the admitted legacy receiver to its fresh eight-phase diagnostic."""
    # Load consumers only after the immutable legacy selection and five-case run.
    from .consumers import ConsumerDiagnostic  # noqa: PLC0415

    require(
        selection.display_backend == "xwayland-openbox",
        "Legacy consumers require the immutable legacy image selection",
    )

    status = probe.status()
    ancestor_pid = status.get("pid")
    require(type(ancestor_pid) is int, "Legacy Broker ancestor identity missing")
    ancestor = OwnedProcess(int(str(ancestor_pid)))
    probe.receiver_ancestor = ancestor
    approved = status.get("approved_process_ids")
    require(
        isinstance(approved, list) and os.getpid() in approved,
        "Legacy receiver was not admitted to the Broker application tree",
    )
    receiver = confined_process(
        pid=os.getpid(),
        uid=os.getuid(),
        gid=os.getgid(),
        ancestor=ancestor.pid,
        selection=selection,
    )
    require(ancestor.valid(), "Legacy Broker ancestor changed during inspection")
    mode = ProducerMode.from_environment(os.environ)
    driver = ConsumerDiagnostic(
        owner=probe, mode=mode, backend="x11", selection=selection
    )
    driver.consumer_result["receiver"] = receiver
    probe.result["native_receiver"] = receiver
    desktop = Desktop()
    try:
        driver.observe_legacy_display(desktop)
    finally:
        # Geometry is complete before the later required-role display loss.
        desktop.close()
    probe.new_pad()
    probe.start_evmapy()
    driver.run_consumers()


def main() -> int:
    """Bound the native run, release input, and publish complete cleanup evidence."""
    # Initialize reporting before immutable selection so even its refusal is durable.
    # This object never runs a backend unless the packaged selection is valid.
    probe: Probe = Probe()
    legacy = True

    def interrupted(signum: int, _frame: FrameType | None) -> None:
        message = "probe interrupted by signal " + str(signum)
        raise InterruptedError(message)

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    signal.signal(signal.SIGALRM, interrupted)
    signal.alarm(240)
    try:
        selection = ImageSelection.load(RUNTIME_ROOT / "image-selection.json")
        legacy = selection.display_backend == "xwayland-openbox"
        if selection.display_backend == "stock-labwc":
            # Ordinary legacy imports do not load the selected native backend.
            from .native import NativeProbe  # noqa: PLC0415 - load native code only after immutable selection

            probe = NativeProbe()
        probe.run()
        if legacy and probe.selected_case is None:
            run_legacy_consumers(probe, selection)
    except (
        ProbeError,
        DiagnosticError,
        OSError,
        TypeError,
        ValueError,
        subprocess.SubprocessError,
    ) as error:
        probe.errors.append(str(error))
        probe.result["status"] = "failed"
    finally:
        signal.alarm(0)
        releases = (
            (probe.stop_evmapy, probe.close_pad)
            if legacy
            else (probe.close_pad, probe.stop_evmapy)
        )
        for release in releases:
            try:
                release()
            except (ProbeError, OSError, subprocess.SubprocessError) as error:
                probe.errors.append("Input release: " + str(error))
                probe.result["status"] = "failed"
        if (
            probe.result["status"] != "passed"
            and os.environ.get("GOW_NATIVE_RESULTS")
            and probe.output is not None
        ):
            try:
                probe.result["failure_capture"] = probe.capture_failure()
            except (ProbeError, DiagnosticError, OSError, ValueError) as error:
                probe.result["failure_capture"] = {
                    "status": "unavailable",
                    "error": str(error),
                }
        # Cleanup remains bounded by each tracked child's wait timeout.
        probe.close()
        expected_cases = RECEIVER_CASES
        completed = {row["name"] for row in probe.cases}
        probe.result["not_run_cases"] = [
            name for name in expected_cases if name not in completed
        ]
    published = probe.publish()
    return 0 if published and probe.result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
