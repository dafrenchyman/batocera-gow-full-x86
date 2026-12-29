#!/usr/bin/env python3
"""Run the installed fixed-session resolution command adapter."""

import runpy

if __name__ == "__main__":
    runpy.run_module(
        "batocera_gow.runtime.display.resolution_adapter", run_name="__main__"
    )
