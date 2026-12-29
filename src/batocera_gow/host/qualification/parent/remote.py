"""Stdlib parent-input request dispatch and private SSH response envelope."""

import json
import sys

from batocera_gow.host.qualification.parent.contracts import (
    MAX_REQUEST_BYTES,
    record,
)
from batocera_gow.host.qualification.parent.process import (
    ParentOperationError,
    failure_record,
)
from batocera_gow.host.qualification.parent.recovery import (
    recover,
)
from batocera_gow.host.qualification.parent.run import (
    run,
)


def _request_result() -> dict[str, object]:
    """Parse and dispatch one bounded request without persisting its payload."""
    payload = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(payload) > MAX_REQUEST_BYTES:
        message = "Parent-input request exceeds finite byte bound"
        raise ValueError(message)
    request = record(json.loads(payload))
    operation = request.get("operation", "run")
    if operation in ("collect", "cleanup"):
        result = recover(request)
    elif operation == "run":
        result = run(request)
    else:
        message = "Unsupported parent-input operation"
        raise ValueError(message)
    return result


def main() -> int:
    """Use the existing SSHTransport JSON envelope without persisting requests."""
    try:
        result = _request_result()
        json.dump({"ok": True, "result": result}, sys.stdout)
    except Exception as error:  # noqa: BLE001  # CLI preserves original private failures.
        private_failure = failure_record(error, operation="parent-input-request")
        if isinstance(error, ParentOperationError):
            for key in (
                "files",
                "cleanup_complete",
                "retained_remote_root",
                "runner",
                "private_output",
                "process_settlement",
                "root_pin",
            ):
                if key in error.facts:
                    private_failure[key] = error.facts[key]
        json.dump({"ok": False, "private_failure": private_failure}, sys.stdout)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
