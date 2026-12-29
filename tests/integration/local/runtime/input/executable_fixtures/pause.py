"""Retain an owned child until the parent explicitly signals it."""

import signal


def main() -> None:
    """Wait for the private lifecycle fixture to terminate this process."""
    signal.pause()


if __name__ == "__main__":
    main()
