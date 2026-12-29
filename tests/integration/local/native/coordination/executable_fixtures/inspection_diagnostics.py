"""Model a noisy imported dependency and private inspection failure categories."""

import os
import sys
from pathlib import Path
from typing import NoReturn

from batocera_gow.runtime.input.admission import DiagnosticError


def require_private_package() -> None:
    """Refuse any transitive project import outside the staged current package."""
    root = Path(os.environ["INSPECTION_PACKAGE_ROOT"]).resolve(strict=True)
    for name, module in sys.modules.items():
        if name == "batocera_gow" or name.startswith("batocera_gow."):
            source = module.__file__
            if source is None or not Path(source).resolve().is_relative_to(root):
                message = "Inspection fixture imported outside its private package"
                raise RuntimeError(message)


def emit_import_output() -> None:
    """Deliberately exercise suppression of dependency output during import."""
    require_private_package()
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
