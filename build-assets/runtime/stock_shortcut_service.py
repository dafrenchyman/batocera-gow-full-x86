#!/usr/bin/python3
"""Run the installed native-only stock shortcut command adapter."""

import runpy

if __name__ == "__main__":
    runpy.run_module("batocera_gow.runtime.stock_shortcut_service", run_name="__main__")
