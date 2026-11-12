#!/usr/bin/env python3
"""Provide only empty session and lobby responses for local cleanup contracts."""

import json
import sys


def main() -> int:
    """Refuse unowned endpoints instead of contacting an external service."""
    endpoint = sys.argv[-1].rsplit("/", 1)[-1]
    if endpoint not in ("sessions", "lobbies"):
        return 2
    sys.stdout.write(json.dumps({"success": True, endpoint: []}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
