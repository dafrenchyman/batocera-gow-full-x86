"""Keep a real session daemon alive across its reload signal."""

import signal
import time
from types import FrameType


def ignore_reload(_number: int, _frame: FrameType | None) -> None:
    """Keep the synthetic daemon running when stock startup requests a reload."""


def main() -> None:
    """Install the reload handler before entering the owned daemon lifetime."""
    signal.signal(signal.SIGHUP, ignore_reload)
    time.sleep(60)


if __name__ == "__main__":
    main()
