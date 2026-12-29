#!/usr/bin/env python3
"""Expose a test-owned Wolf lobby alongside the Docker cleanup model."""

import json
import os
import sys
from pathlib import Path


def main() -> int:
    """Refuse unowned endpoints instead of contacting an external service."""
    endpoint = sys.argv[-1].rsplit("/", 1)[-1]
    if endpoint not in ("sessions", "lobbies"):
        return 2
    rows = []
    if endpoint == "lobbies":
        path = Path(os.environ["CLEANUP_DOCKER_STATE"])
        model = json.loads(path.read_text(encoding="utf-8"))
        if model["lobby"] is not None and model["container_id"] in model["containers"]:
            rows.append(model["lobby"])
    sys.stdout.write(json.dumps({"success": True, endpoint: rows}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
