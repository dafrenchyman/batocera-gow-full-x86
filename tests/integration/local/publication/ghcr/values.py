"""Synthetic registry identity and intrinsic fixture digest."""

import hashlib

REPOSITORY = "/v2/dafrenchyman/batocera-gow-stock-base"
REFERENCE = "ghcr.io/dafrenchyman/batocera-gow-stock-base:exact-fixture"
LOCATION = f"https://ghcr.io{REPOSITORY}/blobs/uploads/session-7?opaque=a%2Bb&keep=%2F"
BEARER = "private-test-bearer"


def digest(body: bytes) -> str:
    """Identify fixture content by its registry digest."""
    return "sha256:" + hashlib.sha256(body).hexdigest()
