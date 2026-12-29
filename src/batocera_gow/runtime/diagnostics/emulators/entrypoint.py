"""Bounded entrypoint observations for owned emulator diagnostics."""

import os
import signal
import stat
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from types import FrameType

from batocera_gow.runtime.diagnostics.emulators.configuration import CONTROLS
from batocera_gow.runtime.diagnostics.emulators.lifecycle.contracts import (
    TransitionError,
)
from batocera_gow.runtime.diagnostics.emulators.probe import EmulatorProbe
from batocera_gow.runtime.diagnostics.emulators.records import record, strings, text
from batocera_gow.runtime.diagnostics.frontend.capture import publish_selected_log
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.emulators.media.models import MediaError
from batocera_gow.runtime.input.lease import input_lease_refusal_causes
from batocera_gow.runtime.resources import RUNTIME_ROOT, publish_json
from batocera_gow.runtime.selection import ImageSelection
from batocera_gow.runtime.stock_contract import STOCK_LOOKUP_REFUSAL


def publish_result(probe: EmulatorProbe) -> bool:
    """Publish only selected fixed log fields and the final private-safe report."""
    try:
        publish_selected_log(
            probe.directory,
            [
                probe.case.identifier + ": " + text(probe.result["status"]),
                *strings(probe.result["errors"]),
            ],
        )
    except (OSError, ValueError, TypeError):
        probe.result["status"] = "failed"
        strings(probe.result["errors"]).append("Selected emulator log unavailable")
    try:
        publish_json(probe.directory / "emulator-probe.json", probe.result)
    except (OSError, ValueError, TypeError):
        return False
    else:
        return True


def main() -> int:
    """Run in an inspected app session and publish private-safe evidence."""
    directory = Path(os.environ.get("GOW_NATIVE_RESULTS", ""))
    require(
        directory == Path("/home/retro/.native-evidence") and os.getuid() != 0,
        "Owned native evidence and app UID are required",
    )
    marker = Path("/home/retro/.native-owner").lstat()
    require(
        stat.S_ISREG(marker.st_mode)
        and marker.st_uid == 0
        and not marker.st_mode & 0o022,
        "Disposable native ownership marker missing",
    )
    control = os.environ.get("GOW_EMULATOR_NEGATIVE_CONTROL", "none")
    require(control in CONTROLS, "Unknown emulator negative control")
    probe = EmulatorProbe(
        directory,
        control,
        reproduce_required=os.environ.get("GOW_EMULATOR_REPRODUCE") == "1",
        case=os.environ.get("GOW_EMULATOR_CASE", "nes-fceumm"),
        image_selection=ImageSelection.load(RUNTIME_ROOT / "image-selection.json"),
        mrboom_display=os.environ.get("GOW_MRBOOM_DISPLAY", "wayland"),
    )

    def interrupted(_number: int, _frame: FrameType | None) -> None:
        message = "Owned emulator diagnostic interrupted"
        raise InterruptedError(message)

    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGALRM):
        signal.signal(signum, interrupted)
    signal.alarm(240)
    try:
        return execute_probe(probe)
    finally:
        signal.alarm(0)


def probe_failure_category(error: Exception) -> str:
    """Classify an already retained failure without changing its precedence."""
    return (
        "os"
        if isinstance(error, OSError)
        else "subprocess"
        if isinstance(error, subprocess.SubprocessError)
        else "transition"
        if isinstance(error, TransitionError)
        else "probe"
        if isinstance(error, ProbeError)
        else "media"
        if isinstance(error, MediaError)
        else "python"
    )


def retain_original_probe_failure(probe: EmulatorProbe, error: Exception) -> None:
    """Save the original refusal before attempting any failure publication."""
    failure: dict[str, object] = {
        "operation": probe.boundary,
        "class": type(error).__name__,
        "message": str(error)[:65536],
        "errno": error.errno if isinstance(error, OSError) else None,
    }
    probe.result["original_failure"] = failure
    if causes := input_lease_refusal_causes(error):
        failure["causes"] = causes
    if isinstance(error, MediaError) and error.code is not None:
        failure["code"] = error.code
        failure["mismatch_fields"] = list(error.mismatch_fields)
    notes: object = getattr(error, "__notes__", None)
    if isinstance(notes, list) and all(isinstance(note, str) for note in notes):
        failure["notes"] = notes


def execute_probe(probe: EmulatorProbe) -> int:
    """Execute and serialize a configured owned probe, including early refusals.

    The entry point admits disposable state before this boundary. Failed reports
    retain only fields actually reached; missing later session arrays stay absent.
    """
    directory, control = probe.directory, probe.control
    published = False

    def final_boundary(name: str) -> None:
        try:
            probe.publication.retain_boundary(name)
        except (OSError, RuntimeError, ValueError, TypeError):
            strings(probe.result["errors"]).append(
                "Causal boundary unavailable: " + name
            )
            probe.result["status"] = "failed"

    try:
        publish_json(
            directory / "startup.json",
            {"uid": os.getuid(), "gid": os.getgid(), "mode": "stock-emulator-exit"},
        )
        probe.run()
    except (
        OSError,
        RuntimeError,
        ValueError,
        ImportError,
        LookupError,
        TypeError,
        ET.ParseError,
        subprocess.SubprocessError,
    ) as error:
        retain_original_probe_failure(probe, error)
        probe.result["errors"] = [
            "Native emulator observation failed",
            type(error).__name__,
        ]
        if isinstance(error, (TransitionError, ProbeError, MediaError)):
            strings(probe.result["errors"]).append(str(error))
        probe.result["status"] = "failed"
        probe.result["failure_observation"] = {
            "boundary": probe.boundary,
            "category": probe_failure_category(error),
            "errno": error.errno if isinstance(error, OSError) else None,
        }
        if probe.process_observation_failure is not None:
            record(probe.result["failure_observation"])["process"] = (
                probe.process_observation_failure
            )
        final_boundary("failure")
        fault = probe.result.get("intentional_fault")
        expected = {
            "withhold-readiness": ("Emulator transition deadline expired",),
            "wrong-window": ("Emulator transition deadline expired",),
            "withhold-chord": (
                "MrBoom stock exit press/release incomplete"
                if probe.case.core == "mrboom"
                else "Native Guide+Start press/release incomplete",
            ),
            "pre-chord-death": (
                "Launcher exited before native chord",
                "Pinned emulator changed or died before chord",
            ),
            "early-native-exit": (
                "Launcher exited before native chord",
                "Pinned emulator changed or died before chord",
            ),
            "launcher-error": (STOCK_LOOKUP_REFUSAL,),
        }
        if (
            isinstance(error, TransitionError)
            and isinstance(fault, dict)
            and fault.get("applied") is True
            and fault.get("control") == control
            and str(error) in expected.get(control, ())
        ):
            probe.result["expected_refusal"] = {
                "control": control,
                "boundary": fault.get("boundary"),
                "condition": str(error),
                "status": "observed",
            }
    finally:
        final_boundary("cleanup-start")
        try:
            probe.close()
        except (OSError, RuntimeError, ValueError, LookupError, TypeError):
            probe.result["status"] = "failed"
            strings(probe.result["errors"]).append(
                "Owned emulator cleanup did not complete"
            )
        else:
            final_boundary("cleanup-returned")
        published = publish_result(probe)
    return (
        0
        if published and probe.result["status"] in ("passed", "skipped-no-media")
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
