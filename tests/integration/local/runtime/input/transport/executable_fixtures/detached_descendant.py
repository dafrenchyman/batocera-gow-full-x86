"""Launch the supplied child command in a separate session and publish its PID."""

import subprocess
import sys
import time


def main() -> None:
    """Keep the parent alive after its detached child becomes observable."""
    # The caller supplies only its resolved sleep executable and fixed arguments.
    child = subprocess.Popen(sys.argv[1:], start_new_session=True)  # noqa: S603
    sys.stdout.write(f"{child.pid}\n")
    sys.stdout.flush()
    time.sleep(60)


if __name__ == "__main__":
    main()
