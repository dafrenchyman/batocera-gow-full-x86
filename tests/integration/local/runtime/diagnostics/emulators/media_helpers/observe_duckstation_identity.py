"""Observe DuckStation identity while preserving stdout and stderr boundaries."""

import json
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.emulators.metadata.identity import (
    duckstation_identity,
)
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError


def main() -> None:
    """Feed retained process output through the installed identity observer."""
    if len(sys.argv) == 4 and sys.argv[1] == "--emit":
        os.write(1, sys.argv[2].encode("utf-8"))
        os.write(2, sys.argv[3].encode("utf-8"))
        raise SystemExit(1)
    stdout_bytes, stderr_bytes = sys.argv[1:3]
    native_spawn = subprocess.Popen

    def spawn(
        _arguments: Sequence[str],
        *,
        stdout: int,
        stderr: int,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.Popen[bytes]:
        return native_spawn(
            [
                sys.executable,
                str(Path(__file__)),
                "--emit",
                stdout_bytes,
                stderr_bytes,
            ],
            stdout=stdout,
            stderr=stderr,
            env=env,
        )

    with (
        patch(
            "batocera_gow.runtime.diagnostics.emulators.metadata.command.subprocess.Popen",
            side_effect=spawn,
        ),
    ):
        try:
            sys.stdout.write(json.dumps(duckstation_identity()) + "\n")
        except ProbeError:
            sys.stdout.write(json.dumps({"status": "nonpassing"}) + "\n")
            raise SystemExit(2) from None


if __name__ == "__main__":
    main()
