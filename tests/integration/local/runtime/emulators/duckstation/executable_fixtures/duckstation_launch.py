"""Run the real wrapper with controlled stock and visual-discovery boundaries."""

import sys
from pathlib import Path

from batocera_gow.runtime.emulators import source_logs as integration_logs
from batocera_gow.runtime.emulators.duckstation import visual as duckstation_visual
from batocera_gow.runtime.emulators.duckstation import wrapper
from batocera_gow.runtime.emulators.duckstation.visual import VisualError


def main() -> None:
    """Select owned paths from argv and let the wrapper exec its stock consumer."""
    wrapper.STOCK_EXECUTABLE = sys.argv[2]
    wrapper.SETTINGS = Path(sys.argv[1])
    witness = Path(sys.argv[3])
    outcome = sys.argv[4]
    if outcome == "source-quota":
        integration_logs.SOURCE_LOG_ROOT = wrapper.SETTINGS.parent / "source-root"

    def discover() -> int:
        """Record discovery and provide its selected success or refusal outcome."""
        witness.write_text("discovery ran", encoding="utf-8")
        if outcome == "failure":
            message = "controlled discovery failure"
            raise VisualError(message)
        return 0x125

    duckstation_visual.discover_visual = discover
    sys.argv = [sys.argv[0], "-batch", "-nogui", "--", "private disc.chd"]
    raise SystemExit(wrapper.main())


if __name__ == "__main__":
    main()
