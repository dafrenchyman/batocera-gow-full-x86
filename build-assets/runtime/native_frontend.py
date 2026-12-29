#!/usr/bin/env python3
"""Run the installed stock-native frontend observer."""

import runpy

if __name__ == "__main__":
    runpy.run_module(
        "batocera_gow.runtime.diagnostics.frontend.native_observation",
        run_name="__main__",
    )
