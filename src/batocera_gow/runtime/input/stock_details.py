"""Read bounded stock bus details bound to the final creator."""

import json
import subprocess
import sys
from collections.abc import Mapping

from batocera_gow.runtime.input.sources import Source
from batocera_gow.runtime.resources import RUNTIME_ROOT

MAX_PACKET = 65536


def stock_details(
    env: Mapping[str, str], final: Source, uid: int, *, timeout: float = 1.0
) -> dict[str, object]:
    """Read real stock bus details and bind its owner to the final creator."""
    result = subprocess.run(
        [
            sys.executable,
            "-E",
            "-s",
            "-B",
            "-m",
            "batocera_gow.runtime.input.bus",
            "details",
        ],
        env=env,
        cwd=RUNTIME_ROOT,
        capture_output=True,
        timeout=timeout,
        check=True,
    )
    value: object = json.loads(result.stdout)
    if (
        len(result.stdout) > MAX_PACKET
        or not isinstance(value, dict)
        or value.get("pid") != final.process.pid
        or value.get("uid") != uid
    ):
        msg = "Stock final service owner changed"
        raise RuntimeError(msg)
    return {str(key): item for key, item in value.items()}
