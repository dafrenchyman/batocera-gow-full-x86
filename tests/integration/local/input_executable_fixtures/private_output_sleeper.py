"""Emit private child output before waiting for owned teardown."""

import sys
import time


def main() -> None:
    """Flush private bytes while leaving the child alive for probe cleanup."""
    sys.stdout.write("private game and environment bytes\n")
    sys.stdout.flush()
    time.sleep(60)


if __name__ == "__main__":
    main()
