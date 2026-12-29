"""Private JSON framing and nonsecret ordinary deployment refusals."""

import json
import sys
from pathlib import Path

from batocera_gow.host.remote_payload.deployment.beta_observation import beta_failure
from batocera_gow.host.remote_payload.deployment.operation import Deployment
from batocera_gow.host.remote_payload.json_data import Json, decode, record, text


def main() -> int:
    """Translate remote failures without echoing private request data."""
    request: dict[str, Json] = {}
    try:
        request = record(decode(sys.stdin.read()))
        root = Path(text(request.get("deployment_root")))
        result = Deployment(root).dispatch(request)
    except (
        OSError,
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        RuntimeError,
    ) as error:
        response: dict[str, Json] = {
            "ok": False,
            "error": (
                "Remote operation refused; check owned paths, request and prerequisites"
            ),
        }
        if request.get("action") in {"read-beta-registration", "activate-beta-copy"}:
            # The client saves this exchange only in its fresh owner-only receipt.
            # Normal CLI output never echoes this private transport body.
            response["private_failure"] = beta_failure(error)
        sys.stdout.write(json.dumps(response) + "\n")
        return 1
    sys.stdout.write(json.dumps({"ok": True, "result": result}) + "\n")
    return 0
