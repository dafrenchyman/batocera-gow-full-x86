"""Observe real backend state and timing only after native startup admits a child."""

import json
import os
from pathlib import Path


def main() -> None:
    """Retain exactly what the stock-consumer boundary can see at exec time."""
    root = Path(os.environ["TEST_RESOLUTION_BACKEND"])
    result = {
        "outputs": json.loads((root / "state.json").read_text(encoding="utf-8")),
        "timing": (root / "home/userdata/system/batocera.conf").read_text(
            encoding="utf-8"
        ),
    }
    (root / "consumer.json").write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    main()
