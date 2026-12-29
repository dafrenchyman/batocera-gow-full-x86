"""Emit bounded, partial, or oversized Docker startup stream transcripts."""

import sys
import time


def main() -> None:
    """Keep real pipe output and the oversized child's lifetime observable."""
    action, log_case = sys.argv[1:]
    if action == "top":
        sys.stdout.write("PID PPID UID COMMAND" + "\n")
        sys.stdout.write("21 1 1000 /usr/bin/emulationstation private-argument" + "\n")
    elif log_case == "oversized":
        sys.stdout.write("x" * 70000)
        sys.stdout.flush()
        time.sleep(30)
    elif log_case == "partial":
        sys.stdout.write("gow-full-x86: D-Bus readiness timed out")
    else:
        sys.stdout.write("private-unclassified-log" + "\n")
        sys.stdout.write("gow-full-x86: D-Bus readiness timed out" + "\n")


if __name__ == "__main__":
    main()
