#!/usr/bin/python3
"""Run only the installed, bounded stock lifecycle callback."""

import runpy
import sys

if __name__ == "__main__":
    # This executable lives in userdata, not beside the image's Python package.
    sys.path.insert(0, "/opt/gow-full-x86")
    if sys.argv[1:] == ["--admission"]:
        runpy.run_module(
            "batocera_gow.runtime.stock_game_hook", run_name="__gow_hook_admission__"
        )
        sys.stdout.write("gow-stock-game-hook-admitted\n")
    else:
        runpy.run_module("batocera_gow.runtime.stock_game_hook", run_name="__main__")
