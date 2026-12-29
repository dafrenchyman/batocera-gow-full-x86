#!/proc/self/exe
"""Witness any forbidden stock exec beside the copied executable fixture."""

# Linux resolves this interpreter from the Python caller without consulting PATH.
# ruff: noqa: EXE003 - Linux Python callers select their own interpreter via procfs.

from pathlib import Path


def main() -> None:
    """Create the launch marker only if the wrapper actually executes this file."""
    Path(__file__).with_name("launched").touch()


if __name__ == "__main__":
    main()
