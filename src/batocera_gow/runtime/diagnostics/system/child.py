"""Fixed application-context and orphan-adoption child roles."""

import json
import os
import sys

from .application import application_context


def main() -> int:
    """Expose only fixed installed app-context and orphan-adoption fixture actions."""
    if sys.argv[1:] == ["context"]:
        sys.stdout.write(json.dumps(application_context()) + "\n")
        return 0
    if sys.argv[1:] == ["adoption-child"]:
        if os.fork() == 0:
            os._exit(17)
        return 0
    message = "System probes enter through installed integration dispatcher"
    raise ValueError(message)


if __name__ == "__main__":
    raise SystemExit(main())
