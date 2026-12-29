"""Qualify the actual interpreter/import/cwd boundary used by host children."""

import argparse
import importlib.util
import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from batocera_gow.host.native_request import RequestError, exchange

ORDINARY_UMASK = 0o022


class Arguments(argparse.Namespace):
    """Read-only child context observation action."""


def observe() -> dict[str, object]:
    """Return only explicit nonsecret execution facts, never environment/argv."""
    spec = importlib.util.find_spec("batocera_gow")
    if spec is None or spec.origin is None:
        message = "Host package import origin is unavailable"
        raise RuntimeError(message)
    current = os.umask(ORDINARY_UMASK)
    os.umask(current)
    return {
        "interpreter": str(Path(sys.executable).resolve(strict=True)),
        "invocation_interpreter": str(Path(sys.executable).absolute()),
        "prefix": sys.prefix,
        "package_origin": str(Path(spec.origin).resolve(strict=True)),
        "cwd": str(Path.cwd().resolve(strict=True)),
        "uid": os.getuid(),
        "gid": os.getgid(),
        "groups": sorted(os.getgroups()),
        "umask": current,
    }


def qualify_host_context(
    *, cwd: Path, environment: Mapping[str, str]
) -> dict[str, object]:
    """Exec the qualified interpreter from the real child cwd before effects.

    A parent-only sys.path adjustment cannot make this subprocess import pass.
    Evidence privacy is explicit and does not change descendant creation policy.
    """
    # Resolving this symlink would silently replace a virtualenv with its base.
    interpreter = Path(sys.executable).absolute()
    process = exchange(
        [
            str(interpreter),
            "-m",
            "batocera_gow.host.qualification.execution_context",
            "--observe",
        ],
        b"",
        cwd=cwd,
        environment=environment,
        timeout=10,
        max_response_bytes=65536,
    )
    if process.facts.get("returncode") != 0:
        message = (
            "Configured host interpreter cannot import the maintained package "
            "from child cwd"
        )
        raise RequestError(message, process)
    result: object = json.loads(process.stdout)
    parent_spec = importlib.util.find_spec("batocera_gow")
    if parent_spec is None or parent_spec.origin is None:
        message = "Maintained parent package import origin is unavailable"
        raise RuntimeError(message)
    expected = Path(parent_spec.origin).resolve(strict=True)
    if (
        not isinstance(result, dict)
        or result.get("package_origin") != str(expected)
        or result.get("cwd") != str(cwd.resolve(strict=True))
        or result.get("interpreter") != str(interpreter.resolve(strict=True))
        or result.get("invocation_interpreter") != str(interpreter)
        or result.get("prefix") != sys.prefix
        or result.get("umask") != ORDINARY_UMASK
    ):
        message = "Host child interpreter/import/cwd/creation policy differs"
        raise RequestError(message, process)
    return {**result, "process_settlement": {**process.facts, "payload_received": True}}


def main() -> int:
    """Emit one bounded read-only context record for invocation admission."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true", required=True)
    parser.parse_args(namespace=Arguments())
    sys.stdout.write(json.dumps(observe(), sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
