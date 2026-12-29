#!/usr/bin/python3
"""Run the installed confined stock hotkey service."""

import runpy

if __name__ == "__main__":
    runpy.run_module("batocera_gow.runtime.input.stock.hotkeys", run_name="__main__")
