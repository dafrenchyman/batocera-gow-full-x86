"""Provide a harmless process whose lifetime belongs to its test."""

import sys
import time


def main() -> None:
    """Announce interpreter readiness, then wait for explicit test cleanup."""
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    time.sleep(60)


if __name__ == "__main__":
    main()
