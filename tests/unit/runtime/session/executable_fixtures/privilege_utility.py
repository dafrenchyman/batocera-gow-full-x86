#!/proc/self/exe
"""Refuse app loader values before execing the literal stock-child command."""

# Linux resolves the Python caller's interpreter without consulting PATH.
# ruff: noqa: EXE003 - the ordinary Python parent selects its interpreter via procfs.

import os
import sys


def main() -> int:
    """Model only the privilege utility's loader boundary, without dropping IDs."""
    if any(key in os.environ for key in ("LD_PRELOAD", "LD_LIBRARY_PATH")):
        sys.stderr.write("application loader reached privilege utility\n")
        return 89
    command = sys.argv[sys.argv.index("--") + 1 :]
    os.execv(command[0], command)  # noqa: S606 - original literal fixture argv, no shell.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
