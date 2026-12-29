#!/usr/bin/env python3
"""Run the installed pre-configgen Xenia wrapper."""

import runpy

if __name__ == "__main__":
    runpy.run_module(
        "batocera_gow.runtime.emulators.xenia.launcher", run_name="__main__"
    )
