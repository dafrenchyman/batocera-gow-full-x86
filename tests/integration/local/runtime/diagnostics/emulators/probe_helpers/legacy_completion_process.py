"""Own inert original game and launcher lifetimes for stock completion tests."""

import sys
import time
from pathlib import Path


def main() -> None:
    """Keep the game live or await the fixture's explicit stock-return signal."""
    if sys.argv[1] == "game":
        time.sleep(30)
        return
    if sys.argv[1] != "launcher":
        message = "Unknown completion fixture role"
        raise ValueError(message)
    returned = Path(sys.argv[2])
    while not returned.exists():
        time.sleep(0.01)


if __name__ == "__main__":
    main()
