"""Real child faults for resolution/timing evidence, never native mode proof."""

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch


def main() -> int:
    """Leave original partial bytes or mutate a disposable protected policy."""
    if sys.argv[1] == "outputs":
        print(sys.argv[2])  # noqa: T201 - synthetic backend output is the child protocol.
        return 0
    if sys.argv[1] == "timeout":
        receipt = (
            Path(os.environ["GOW_RESOLUTION_RECEIPT_DIR"]) / "outcome-partial.json"
        )
        receipt.write_bytes(b'{"stage":')
        receipt.chmod(0o600)
        os.write(1, b"original partial stdout\x00\xff\n")
        os.write(2, b"original partial stderr\x00\xfe\n")
        time.sleep(10)
        return 0
    home = Path(sys.argv[2])
    # Only this control loads application APIs; the timeout writer starts first.
    from batocera_gow.runtime import system_timing  # noqa: PLC0415 - keep the real timeout writer independent of application import latency.
    from batocera_gow.runtime.selection import profile_selection  # noqa: PLC0415 - selected fixture context is needed only for the policy control.
    from batocera_gow.runtime.timing_default import supply_timing_default  # noqa: PLC0415 - only the policy control needs the actual supplier.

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
        patch.object(system_timing, "HOME", home),
        patch(
            "batocera_gow.runtime.system_timing.ImageSelection.load",
            return_value=selection,
        ),
        patch.object(system_timing, "supply_timing_default", mutate_then_refuse),
        patch.object(sys, "argv", ["system_timing", "pending-journal"]),
    ):
        return system_timing.main()


if __name__ == "__main__":
    raise SystemExit(main())
