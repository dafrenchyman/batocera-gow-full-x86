"""Case-local protected stock inventory and retained SHARE headers."""

import json
import stat
from pathlib import Path

import pytest

from tests.integration.local.builder.inventory.fixtures import (
    directory,
    regular,
    write_tar,
)


@pytest.fixture
def protected(tmp_path: Path) -> tuple[Path, Path]:
    """Retain the original snapshot and a header-readable SHARE layer."""
    parent = {
        "type": stat.S_IFDIR,
        "mode": 0o755,
        "uid": 123,
        "gid": 456,
        "mtime_ns": 17_123_456_789,
        "xattrs": {},
    }
    stock_file = {
        "type": stat.S_IFREG,
        "mode": 0o644,
        "uid": 0,
        "gid": 0,
        "mtime_ns": 0,
        "xattrs": {},
        "size": 5,
    }
    stock = tmp_path / "stock-manifest.json"
    stock.write_text(
        json.dumps(
            {
                "schema": 2,
                "entries": {
                    "/": parent,
                    "/opt": parent,
                    "/usr": parent,
                    "/usr/stock": stock_file,
                },
            }
        ),
        encoding="utf-8",
    )
    share = write_tar(
        tmp_path / "stock-share-layer.tar",
        [
            directory("."),
            directory("opt"),
            directory("opt/gow-full-x86"),
            regular("opt/gow-full-x86/stock-share.tar"),
        ],
    )
    return stock, share
