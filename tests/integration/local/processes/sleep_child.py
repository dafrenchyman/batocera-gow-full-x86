"""Keep an unrelated child alive while owned SSH timeout cleanup runs."""

import time


def main() -> None:
    """Remain alive until the test owner terminates this exact process."""
    time.sleep(60)


if __name__ == "__main__":
    main()
