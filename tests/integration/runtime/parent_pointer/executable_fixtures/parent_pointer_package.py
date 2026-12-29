"""Exercise the real networkless native-library packaging boundary."""

import argparse
from pathlib import Path

from batocera_gow.builder.additions.compiler import compile_parent_pointer


class Arguments(argparse.Namespace):
    """One independently owned staging tree."""

    destination: Path | None = None


def main() -> None:
    """Compile the declared native selection without constructing a whole image."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args(namespace=Arguments())
    assert arguments.destination is not None
    compile_parent_pointer(arguments.destination)


if __name__ == "__main__":
    main()
