#!/usr/bin/env python3
"""Inspect the selected Docker argv and consume mounted stock bytes."""

import hashlib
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
        next(src for src, dst in mounts.items() if dst == "/inputs/stock_root")
    )
    output = Path(next(src for src, dst in mounts.items() if dst == "/work"))
    digest = hashlib.sha256(stock.read_bytes()).hexdigest()
    (output / "consumed-stock.sha256").write_text(digest, encoding="utf-8")
    exit_code = int(os.environ["BUILD_FIXTURE_DOCKER_EXIT"])
    if exit_code:
        raise SystemExit(exit_code)
    (output / "package-manifest.json").write_text(
        json.dumps({"consumed_stock_sha256": digest}), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
