#!/usr/bin/python3
"""Generate final DuckStation settings before invoking the packaged wrapper."""

import os
from pathlib import Path


def main() -> None:
    """Write the selected renderer and retain stock-style consumer arguments."""
    settings = Path("/userdata/system/configs/duckstation/settings.ini")
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(
        "[GPU]\nRenderer=" + os.environ["GOW_FIXTURE_RENDERER"] + "\n",
        encoding="utf-8",
    )
    os.execvp(  # noqa: S606  # Exercise wrapper discovery through the fixture-controlled PATH.
        "duckstation-qt",  # noqa: S607 - The fixture selects this wrapper through PATH.
        ["duckstation-qt", "-batch", "-nogui", "--", "fixture disc.chd"],
    )


if __name__ == "__main__":
    main()
