#!/usr/bin/env python3
"""Select the complete immutable-configured legacy or native runtime."""

import runpy

if __name__ == "__main__":
    runpy.run_module("batocera_gow.runtime.session.startup", run_name="__main__")
