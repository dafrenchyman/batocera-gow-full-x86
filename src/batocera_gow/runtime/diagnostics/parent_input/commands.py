"""Dispatch finite installed parent-input consumer roles."""

import argparse
from typing import Protocol, cast

from .receiver import client
from .stock_client import combined_client, disconnect_client


class Arguments(argparse.Namespace):
    """Explicit fixture execution role and owned producer socket."""


class _ParsedArguments(Protocol):
    """Attributes populated by the installed parent-input parser."""

    role: str
    backend: str


def main() -> int:
    """Dispatch only the two finite fixture roles."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "role",
        choices=("client", "stock-client", "disconnect-client"),
    )
    parser.add_argument("--backend", choices=("wayland", "x11"), required=True)
    # argparse populates the protocol fields only on the completed parse.
    parsed = parser.parse_args(namespace=Arguments())
    arguments = cast("_ParsedArguments", cast("object", parsed))
    if arguments.backend not in ("wayland", "x11"):
        message = "Unknown installed parent display backend"
        raise ValueError(message)
    if arguments.role == "stock-client":
        return combined_client(arguments.backend)
    if arguments.role == "disconnect-client":
        return disconnect_client(arguments.backend)
    return client(arguments.backend)


if __name__ == "__main__":
    raise SystemExit(main())
