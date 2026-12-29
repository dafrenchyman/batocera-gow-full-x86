"""Run the explicitly selected normal-native frontend observation."""

import math
import os
import signal
import subprocess
import time
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend.capture import publish_selected_log
from batocera_gow.runtime.diagnostics.frontend.legacy import frontend_ready_flag
from batocera_gow.runtime.display.producer import load_producer_mode
from batocera_gow.runtime.input.admission import DiagnosticError
from batocera_gow.runtime.input.lease import input_permitted
from batocera_gow.runtime.resources import publish_json

from . import identity, keyboard_challenge, menu, native_capture


def observe_frontend(directory: Path, timeout: float) -> int:
    """Correlate stock readyflag, app ancestry, active app-ID and real capture."""
    if os.getuid() <= 0 or timeout <= 0 or not math.isfinite(timeout):
        message = "Native observer requires non-root and finite timeout"
        raise DiagnosticError(message)
    mode = load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
    publish_json(
        directory / "startup.json",
        {
            "uid": os.getuid(),
            "gid": os.getgid(),
            "mode": "normal-native-frontend-observer",
        },
    )
    result: dict[str, object] = {
        "schema": 1,
        "status": "failed",
        "captures": [],
        "errors": [],
    }
    deadline = time.monotonic() + timeout
    try:
        armed = False
        while time.monotonic() < deadline:
            try:
                input_permitted()
                armed = True
            except InterruptedError:
                if armed:
                    raise
                time.sleep(0.05)
                continue
            status = identity.native_status(identity.INPUT_STATUS)
            flag = frontend_ready_flag(identity.FRONTEND_READY, os.getuid())
            if (
                status is not None
                and flag is not None
                and native_capture.active_frontend(deadline=deadline)
            ):
                frontend = identity.frontend_candidate(
                    identity.find_frontend_identity(
                        identity.frontend_compositor(status)
                    ),
                    flag,
                )
                if os.environ.get("GOW_INTEGRATION_CASE", "").startswith("frontend/"):
                    result.update(frontend=frontend, transport=status)
                    # Integration-only import avoids pulling device-free setup
                    # back into production runtime's import/initialization cycle.
                    from batocera_gow.runtime.diagnostics.system.resolution import (  # noqa: PLC0415 - invocation-only diagnostic dependency.
                        collection as resolution_collection,
                    )

                    result["resolution_contract"] = (
                        resolution_collection.collect_resolution_contract(
                            selection=identity.NATIVE_SELECTION,
                            directory=directory,
                            deadline=deadline,
                        )
                    )
                # The first required image comes after resolution preparation,
                # before input or NoCore. Only visual review can admit a menu.
                captures = [
                    native_capture.frontend_checkpoint(
                        capture_path=directory / "frontend-ready.png",
                        mode=mode,
                        status=status,
                        frontend=frontend,
                        deadline=deadline,
                    ),
                ]
                consumers: list[dict[str, object]] = []
                result.update(
                    frontend=frontend,
                    transport=status,
                    consumers=consumers,
                    captures=captures,
                )
                if os.environ.get("GOW_NATIVE_KEYBOARD") == "key-menu-once":
                    result["keyboard_source"] = keyboard_challenge.probe_keyboard(
                        directory=directory,
                        mode=mode,
                        checkpoint=result,
                        deadline=deadline,
                        captures=captures,
                    )
                for protocol in ("wayland", "x11"):
                    consumer, capture = menu.probe_menu(
                        directory=directory,
                        mode=mode,
                        status=status,
                        protocol=protocol,
                        deadline=deadline,
                    )
                    consumers.append(consumer)
                    captures.append(capture)
                native_capture.wait_frontend_activation(
                    deadline=deadline,
                    status=status,
                    flag=flag,
                    frontend=frontend,
                )
                capture = native_capture.frontend_checkpoint(
                    capture_path=directory / "frontend-returned.png",
                    mode=mode,
                    status=status,
                    frontend=frontend,
                    deadline=deadline,
                )
                captures.append(capture)
                result.update(status="passed", returned_frontend=frontend)
                break
            time.sleep(0.05)
        else:
            message = "Normal native frontend readiness deadline expired"
            raise DiagnosticError(message)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        result["status"] = "failed"
        result["errors"] = [
            str(error) if isinstance(error, DiagnosticError) else type(error).__name__,
            *getattr(error, "__notes__", []),
        ]
    selected_errors = result["errors"]
    lines = (
        [str(value) for value in selected_errors]
        if isinstance(selected_errors, list)
        else []
    )
    publish_selected_log(
        directory,
        [
            "normal native frontend observation: " + str(result["status"]),
            *lines,
        ],
    )
    publish_json(directory / "frontend-probe.json", result)
    return 0 if result["status"] == "passed" else 1


def main() -> int:
    """Run only the normal frontend's explicitly enabled owned observation."""

    def interrupted(signum: int, _frame: object) -> None:
        raise InterruptedError(signum)

    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
        signal.signal(signum, interrupted)
    timeout = float(os.environ["GOW_NATIVE_FRONTEND_TIMEOUT"])
    signal.alarm(int(timeout) + 20)
    try:
        return observe_frontend(Path(os.environ["GOW_NATIVE_RESULTS"]), timeout)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    raise SystemExit(main())
