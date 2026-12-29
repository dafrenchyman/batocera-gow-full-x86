"""Owned renewable input leases with synthetic root metadata and time."""

import json
import os
from collections.abc import Callable
from pathlib import Path

import pytest


@pytest.fixture
def root_lease(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, Callable[[object], None]]:
    """Model only the root owner prerequisite; keep file I/O and metadata real."""
    lease = tmp_path / "input-lease.json"
    lease.write_bytes(b"{}")
    lease.chmod(0o600)
    identity = lease.stat().st_dev, lease.stat().st_ino
    original_fstat = os.fstat

    def owned_stat(descriptor: int) -> os.stat_result:
        info = original_fstat(descriptor)
        if (info.st_dev, info.st_ino) == identity:
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    def renew(expiry: object) -> None:
        lease.write_text(json.dumps({"expires": expiry}), encoding="utf-8")

    monkeypatch.setattr("batocera_gow.runtime.input.lease.os.fstat", owned_stat)
    monkeypatch.setattr(
        "batocera_gow.runtime.input.lease.time.monotonic", lambda: 100.0
    )
    monkeypatch.setenv("GOW_NATIVE_LEASE", str(lease))
    return lease, renew
