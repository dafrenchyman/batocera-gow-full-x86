#!/usr/bin/env python3
"""Inspect the selected Docker argv and consume mounted stock bytes."""

import json
import os
import sys
from pathlib import Path


def main() -> None:
    """Publish consumed-stock evidence before the configured process outcome."""
    prefix = json.loads(os.environ["BUILD_FIXTURE_DOCKER_PREFIX"])
    assert sys.argv[1 : len(prefix) + 1] == prefix
    args = sys.argv[len(prefix) + 1 :]
    assert args[:4] == ["run", "--rm", "--network", "none"]
    assert "fixture-builder" in args
    assert "--inside" in args
    mounts: dict[str, str] = {}
    for arg in args:
        if arg.startswith("type=bind,src="):
            source, destination = (
                part.split("=", 1)[1] for part in arg.split(",")[1:3]
            )
            mounts[source] = destination
    stock = Path(
        next(src for src, dst in mounts.items() if dst == "/inputs/base_share_layer")
    )
    output = Path(next(src for src, dst in mounts.items() if dst == "/work"))
    (output / "consumed-base-share").write_bytes(stock.read_bytes())
    exit_code = int(os.environ["BUILD_FIXTURE_DOCKER_EXIT"])
    if exit_code:
        raise SystemExit(exit_code)
    (output / "package-manifest.json").write_text(
        json.dumps({"verified_stock_paths": 1}), encoding="utf-8"
    )
    (output / "package-manifest.json").chmod(0o444)


if __name__ == "__main__":
    main()
