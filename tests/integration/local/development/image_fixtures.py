"""Image fixtures."""

import io
import json
import tarfile
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.host.native_request import Exchange


def image_wire(
    installed: Path,
    command: Sequence[str],
    payload: bytes,
    *,
    timeout: float,
    max_response_bytes: int,
) -> Exchange:
    """Supply only unavailable Docker wire bytes to real staging operations."""
    assert payload == b""
    assert timeout > 0
    assert max_response_bytes > 0
    action = command[1]
    if action == "create":
        output = ("a" * 64 + "\n").encode()
    elif action == "start":
        selection = json.loads((installed / "image-selection.json").read_bytes())
        version = "3.14.5" if selection["release"] == "44" else "3.12.8"
        output = f"Python {version}\n".encode()
    elif action == "cp":
        relative = command[2].split("/opt/gow-full-x86/", 1)[1]
        source_path = installed / relative
        if not source_path.exists():
            return Exchange(stdout=b"", stderr=b"absent", facts={"returncode": 1})
        encoded = io.BytesIO()
        with tarfile.open(fileobj=encoded, mode="w") as archive:
            archive.add(source_path, arcname=source_path.name)
        output = encoded.getvalue()
    elif action == "run":
        output = (
            b"regular file:1234\n"
            if command[-1].endswith("stock-share.tar")
            else b"/nix/store/selected/tool:regular file\n"
        )
    else:
        assert action == "rm"
        output = b""
    return Exchange(stdout=output, stderr=b"", facts={"returncode": 0})
