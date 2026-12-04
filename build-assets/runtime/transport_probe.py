#!/usr/bin/python3
"""Run the installed stock-input diagnostic."""

import runpy

if __name__ == "__main__":
    runpy.run_module(
        "batocera_gow.runtime.diagnostics.transport_probe_entrypoint",
        run_name="__main__",
    )
