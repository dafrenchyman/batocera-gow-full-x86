"""Run the real probe CLI with a real staged immutable selection file.

Only the installed root location and its kernel UID observation are modeled.
ImageSelection.load still checks real type, link, mode, bytes and supported fields.
No native producer, display, stock command or probe behavior is replaced.
"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.input.receiver import (
    entrypoint as transport_probe_entrypoint,
)


def main() -> int:
    """Borrow one test-owned installed tree, leaving production selection strict."""
    root = Path(sys.argv[1])
    selection = root / "image-selection.json"
    original = Path.lstat

    def root_owned(path: Path) -> os.stat_result:
        info = original(path)
        if path == selection:
            fields = list(info)
            fields[4] = 0
            return os.stat_result(fields)
        return info

    with (
        patch.object(transport_probe_entrypoint, "RUNTIME_ROOT", root),
        patch.object(Path, "lstat", root_owned),
    ):
        return transport_probe_entrypoint.main()


if __name__ == "__main__":
    raise SystemExit(main())
