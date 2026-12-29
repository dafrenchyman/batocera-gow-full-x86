"""Installed native diagnostic mode dispatch."""

import json
import os
import signal
import sys
from pathlib import Path

from batocera_gow.runtime.diagnostics.frontend.capture import (
    BOOTSTRAP_CAPTURE_ARGUMENT_COUNT,
    CAPTURE_ARGUMENT_COUNT,
    FAILURE_CAPTURE_ARGUMENT_COUNT,
    validate_timeout,
)
from batocera_gow.runtime.diagnostics.frontend.capture import (
    main as capture_main,
)
from batocera_gow.runtime.diagnostics.frontend.legacy import observe_frontend
from batocera_gow.runtime.diagnostics.input.inspection.package import inspect_runtime
from batocera_gow.runtime.input.admission import DiagnosticError, object_value

_FRONTEND_ALARM_GRACE = 15


def main() -> int:
    """Expose bounded inspection or the normal frontend's child observer."""
    arguments = sys.argv[1:]
    if (len(arguments) == CAPTURE_ARGUMENT_COUNT and arguments[0] == "capture") or (
        len(arguments)
        in (FAILURE_CAPTURE_ARGUMENT_COUNT, BOOTSTRAP_CAPTURE_ARGUMENT_COUNT)
        and arguments[0] == "capture-failure"
    ):
        return capture_main()
    if arguments == ["inspect"]:
        json.dump(inspect_runtime(object_value(json.load(sys.stdin))), sys.stdout)
        return 0
    if arguments == ["frontend"]:

        def interrupted(signum: int, _frame: object) -> None:
            """Abort observation but retain evidence and owned-resource cleanup."""
            message = "Frontend observer interrupted: " + str(signum)
            raise InterruptedError(message)

        for signum in (signal.SIGALRM, signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, interrupted)
        try:
            timeout = float(os.environ["GOW_NATIVE_FRONTEND_TIMEOUT"])
            validate_timeout(timeout)
        except (KeyError, ValueError, DiagnosticError) as error:
            message = "Expected a finite positive frontend diagnostic timeout"
            raise DiagnosticError(message) from error
        signal.alarm(int(timeout) + _FRONTEND_ALARM_GRACE)
        return observe_frontend(Path(os.environ["GOW_NATIVE_RESULTS"]), timeout)
    message = "Expected inspect or frontend diagnostic mode"
    raise DiagnosticError(message)


if __name__ == "__main__":
    raise SystemExit(main())
