#!/usr/bin/env python3
"""Run the maintained GitHub model with its explicit owned sibling inputs."""

import os
import sys
from pathlib import Path


def main() -> None:
    """Forward unchanged GitHub arguments to the synthetic process model."""
    directory = Path(__file__).absolute().parent
    fixture = directory / "process_fixture.py"
    state = directory / "state.json"
    interpreter = (directory / "python-path").read_text(encoding="utf-8")
    os.execv(  # noqa: S606 - explicit private interpreter and maintained local fixture.
        interpreter,
        [interpreter, str(fixture), str(state), "gh", *sys.argv[1:]],
    )


if __name__ == "__main__":
    main()
