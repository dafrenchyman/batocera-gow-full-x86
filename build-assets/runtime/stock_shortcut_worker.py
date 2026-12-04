#!/usr/bin/python3
"""Run the installed fixed confined stock shortcut child."""

import runpy

if __name__ == "__main__":
    runpy.run_module("batocera_gow.runtime.stock_shortcut_worker", run_name="__main__")
