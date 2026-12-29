#!/usr/bin/python3
"""Run the installed stock-emulator diagnostic."""

import runpy

if __name__ == "__main__":
    runpy.run_module(
        "batocera_gow.runtime.diagnostics.emulators.entrypoint", run_name="__main__"
    )
