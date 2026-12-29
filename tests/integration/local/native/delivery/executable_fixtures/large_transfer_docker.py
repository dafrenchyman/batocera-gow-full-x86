#!/usr/bin/env python3
"""Save a large source and verify the exact compressed load stream."""

import gzip
import io
import json
import os
import shutil
import sys
from pathlib import Path


def main() -> None:
    """Read source and receipt paths from explicit per-test environment values."""
    source_path = Path(os.environ["BUILD_FIXTURE_ARCHIVE_SOURCE"])
    if sys.argv[1:3] == ["image", "save"]:
        assert sys.argv[3:] == ["sha256:" + "a" * 64]
        with source_path.open("rb") as source:
            shutil.copyfileobj(source, sys.stdout.buffer)
        return
    assert sys.argv[1:] == ["image", "load"]
    encoded = sys.stdin.buffer.read()
    with (
        gzip.GzipFile(fileobj=io.BytesIO(encoded)) as actual,
        source_path.open("rb") as expected,
    ):
        while block := expected.read(1048576):
            assert actual.read(len(block)) == block
        assert actual.read(1) == b""
    Path(os.environ["BUILD_FIXTURE_ARCHIVE_RECEIPT"]).write_text(
        json.dumps(
            {
                "raw_bytes": source_path.stat().st_size,
                "encoded_bytes": len(encoded),
            }
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
