"""Unsettled runtime private pipes retain their unclassified acquired bytes."""

import os
import time
import uuid
from pathlib import Path

from batocera_gow.host.native.artifacts.publisher import Artifacts
from batocera_gow.host.native.artifacts.readers import read_private_artifact
from batocera_gow.runtime.emulators.output import PrivateOutput


def test_unfinished_private_pipe_retains_unclassified_original_bytes(
    tmp_path: Path,
) -> None:
    """An open writer prevents EOF without hiding the bytes already acquired."""
    descriptor, writer = os.pipe()
    output = PrivateOutput(os.fdopen(descriptor, "rb", buffering=0))
    original = bytes((255, 0)) + b"unclassified-without-newline"
    try:
        os.write(writer, original)
        deadline = time.monotonic() + 1
        while output.retained_bytes < len(original) and time.monotonic() < deadline:
            time.sleep(0.005)
        assert output.read_complete(timeout=0.01) is None
        payload, state = output.snapshot_original()
        assert payload == original
        assert state["eof"] is False
        assert state["original_total_unknown"] is True
        with Artifacts(tmp_path / "evidence", uuid.uuid4().hex) as artifacts:
            artifacts.put("unfinished-private.log", payload)
            assert (
                read_private_artifact(artifacts.path / "unfinished-private.log")
                == original
            )
    finally:
        os.close(writer)
        output.close()
