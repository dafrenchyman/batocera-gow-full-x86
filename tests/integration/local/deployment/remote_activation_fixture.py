"""Exercise delivered stdlib activation with a failing service restart."""

import json
import sys
from contextlib import suppress
from pathlib import Path

from batocera_gow.host.remote_payload.deployment.activation import activate_config


def broken_restart() -> None:
    """Refuse the restart after the replacement configuration has been published."""
    message = "restart failed"
    raise RuntimeError(message)


def main() -> None:
    """Report configuration metadata and ownership after the failed restart."""
    request = json.load(sys.stdin)
    path = Path(request["path"])
    owned: list[bool] = []
    with suppress(RuntimeError):
        activate_config(
            path,
            request["expected_config"],
            "new\n",
            lambda: None,
            broken_restart,
            owned.append,
        )
    sys.stdout.write(
        json.dumps(
            {
                "owned": owned,
                "text": path.read_text(encoding="utf-8"),
                "mode": path.stat().st_mode & 0o777,
            }
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
