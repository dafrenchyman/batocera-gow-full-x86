"""Exit after readiness and input, retaining an intentional logging format error."""

import logging
import sys
from pathlib import Path


def main() -> None:
    """Emit the real logging diagnostic independently of successful child exit."""
    Path(sys.argv[1]).touch()
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    sys.stdin.buffer.readline()
    logging.basicConfig()
    logger = logging.getLogger()
    message = "private diagnostic"
    logger.error(message, "private argument")


if __name__ == "__main__":
    main()
