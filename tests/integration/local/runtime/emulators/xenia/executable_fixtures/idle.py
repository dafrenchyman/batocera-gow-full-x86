"""Keep an original process actor live until its owning test terminates it."""

import time


def main() -> None:
    """Retain the original thirty-second natural bound without external effects."""
    time.sleep(30)


if __name__ == "__main__":
    main()
