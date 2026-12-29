"""Exit normally only after the owner observes readiness and sends completion."""

import sys


def main() -> int:
    """Keep an observable owned lifetime without a signal-based forced stop."""
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    return 0 if sys.stdin.readline() == "complete\n" else 1


if __name__ == "__main__":
    raise SystemExit(main())
