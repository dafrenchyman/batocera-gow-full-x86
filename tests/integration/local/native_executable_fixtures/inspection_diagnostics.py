"""Model a noisy imported dependency and private inspection failure categories."""

import os
import sys
from typing import NoReturn


class DiagnosticError(RuntimeError):
    """Represent the packaged reader's recognized diagnostic exception type."""


def emit_import_output() -> None:
    """Deliberately exercise suppression of dependency output during import."""
    secret = os.environ["INSPECTION_SECRET"]
    sys.stdout.write(secret + "\n")
    sys.stderr.write(secret + "\n")


def inspect_runtime(request: dict[str, object]) -> NoReturn:
    """Raise the selected real exception without generating executable source."""
    del request
    secret = os.environ["INSPECTION_SECRET"]
    failure = os.environ["INSPECTION_FAILURE"]
    if failure == "uinput":
        message = "Native app cannot read/write uinput"
        raise DiagnosticError(message)
    if failure.startswith("native:"):
        raise DiagnosticError(failure.removeprefix("native:"))
    if failure == "diagnostic":
        raise DiagnosticError(secret)
    if failure == "runtime":
        raise RuntimeError(secret)
    if failure == "unknown-type":
        raise type(secret, (Exception,), {})(secret)
    raise FileNotFoundError(2, secret, "/private/" + secret)


# Import noise is intentional test input. The real reader must suppress it before
# it imports this module, as well as sanitize exceptions from inspect_runtime.
emit_import_output()


if __name__ == "__main__":
    inspect_runtime({})
