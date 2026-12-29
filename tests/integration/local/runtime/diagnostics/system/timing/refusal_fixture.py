"""Real child faults retaining timing operands before owned fixture cleanup."""

import sys
from pathlib import Path
from unittest.mock import patch

from batocera_gow.runtime.diagnostics.system.timing import entrypoint, policy
from batocera_gow.runtime.display.timing_default import supply_timing_default
from batocera_gow.runtime.selection import ImageSelection, profile_selection


def main() -> int:
    """Mutate a disposable policy at its real interrupted-journal boundary."""
    home = Path(sys.argv[2])

    original = supply_timing_default
    fault = sys.argv[1]

    def mutate_then_refuse(*, home: Path, producer_refresh: int) -> object:
        if producer_refresh == 120:
            policy = home / "userdata/system/batocera.conf"
            if fault == "oversize":
                policy.write_bytes(b"x" * (1024 * 1024 + 1))
            else:
                with policy.open("ab") as stream:
                    stream.write(b"# unexpected protected mutation\n")
        return original(home=home, producer_refresh=producer_refresh)

    selection = profile_selection("batocera-v43.1-generic")
    with (
        patch.object(entrypoint, "HOME", home),
        patch.object(ImageSelection, "load", return_value=selection),
        patch.object(policy, "supply_timing_default", mutate_then_refuse),
        patch.object(sys, "argv", ["system_timing", "pending-journal"]),
    ):
        return entrypoint.main()


if __name__ == "__main__":
    raise SystemExit(main())
