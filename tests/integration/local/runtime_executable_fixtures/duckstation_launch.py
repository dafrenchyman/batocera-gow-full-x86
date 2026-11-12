"""Run the real wrapper with controlled stock and visual-discovery boundaries."""

import sys
from pathlib import Path

from batocera_gow.runtime import duckstation_wrapper as wrapper
from batocera_gow.runtime.duckstation_visual import VisualError


def main() -> None:
    """Select owned paths from argv and let the wrapper exec its stock consumer."""
    wrapper.STOCK_EXECUTABLE = sys.argv[2]

    def discover() -> int:
        """Record discovery and provide its selected success or refusal outcome."""
        Path(sys.argv[3]).write_text("discovery ran", encoding="utf-8")
        if sys.argv[4] == "failure":
            message = "controlled discovery failure"
            raise VisualError(message)
        return 0x125

    wrapper.launch(
        ["-batch", "-nogui", "--", "private disc.chd"], Path(sys.argv[1]), discover
    )


if __name__ == "__main__":
    main()
