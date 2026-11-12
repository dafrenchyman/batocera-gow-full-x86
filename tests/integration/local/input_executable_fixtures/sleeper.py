"""Provide a harmless process whose lifetime belongs to its test."""

import time


def main() -> None:
    """Remain live for the test's explicit process cleanup."""
    time.sleep(60)


if __name__ == "__main__":
    main()
