"""Finite checked parent pytest-driver entry, not code generated over stdin."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Protocol, cast

from batocera_gow.host.qualification.execution_context import observe
from batocera_gow.host.qualification.parent.resources import admit_resources


class Arguments(argparse.Namespace):
    """Concrete driver namespace populated only by the argument parser."""


class _DriverOptions(Protocol):
    """Exact parsed driver identity and fixed pytest arguments."""

    docker: str
    name: str
    image: str
    proof: Path
    deadline: float
    command: list[str]


def main() -> int:
    """Admit actual driver resources, preserve execution context and exec pytest."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--deadline", type=float, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    # argparse supplies the protocol fields only after a successful parse.
    args = cast(
        "_DriverOptions", cast("object", parser.parse_args(namespace=Arguments()))
    )
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if command[:2] != ["-m", "pytest"]:
        message = "The parent driver only executes its maintained pytest adapter"
        raise ValueError(message)
    os.umask(0o022)
    proof = admit_resources(
        docker=[args.docker], name=args.name, image=args.image, deadline=args.deadline
    )
    args.proof.write_text(json.dumps(proof), encoding="utf-8")
    args.proof.chmod(0o600)
    context = args.proof.with_name("parent-driver-context.json")
    context.write_text(json.dumps(observe(), sort_keys=True), encoding="utf-8")
    context.chmod(0o600)
    # The qualified interpreter execs only the fixed, validated pytest adapter.
    os.execv(sys.executable, [sys.executable, *command])  # noqa: S606
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
