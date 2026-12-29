"""Interrupt a bounded real helper without Docker, SSH or production resources."""

import json
import signal
import sys
import time
from pathlib import Path
from unittest.mock import patch

import batocera_gow.common.files as native_files
import batocera_gow.host.remote_payload.native.request as target_request
from batocera_gow.host.remote_payload.native import target


def wait_for_deadline(depth: int) -> None:
    """Leave a private local value out of the interrupted-frame observation."""
    private_value = "private-local-value-must-not-be-retained"
    if depth:
        wait_for_deadline(depth - 1)
    signal.pause()
    raise AssertionError(private_value)


class DeadlineOperations(target.Operations):
    """Replace only dispatch effects while retaining the real helper boundary."""

    def recovery(self, transcript: Path, mode: str) -> dict[str, object]:
        """Publish actual request budgets without touching the owned reservation."""
        action = self.request["action"]
        with transcript.open("a", encoding="utf-8") as log:
            log.write(json.dumps([action, self.request["timeout"]]) + "\n")
        if action == "retention_inspect":
            return {"complete": False, "protected": []}
        if action == "image_preflight":
            if mode == "expire":
                time.sleep(0.25)
            return {
                "root_pin": native_files.identity(
                    Path(str(self.request["host_root"])).stat()
                )
            }
        if action != "image_remove_state":
            message = "Unexpected recovery operation"
            raise ValueError(message)
        if mode == "expire":
            wait_for_deadline(0)
        return {"removed": False}

    def dispatch(self) -> dict[str, object]:
        """Wait for this helper's actual request timer in a known nested function."""
        if len(sys.argv) == 4:
            return self.recovery(Path(sys.argv[2]), sys.argv[3])
        wait_for_deadline(int(sys.argv[1]))
        message = "The helper deadline did not interrupt dispatch"
        raise AssertionError(message)


if __name__ == "__main__":
    with patch.object(target_request, "Operations", DeadlineOperations):
        raise SystemExit(target_request.main())
