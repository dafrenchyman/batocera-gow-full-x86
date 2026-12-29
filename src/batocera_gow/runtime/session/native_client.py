"""Admit native output and timing before owning the unprivileged application."""

import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from functools import partial
from pathlib import Path

from batocera_gow.runtime.display.producer import load_producer_mode
from batocera_gow.runtime.display.resolution_adapter import ResolutionAdapter
from batocera_gow.runtime.display.timing_default import supply_timing_default
from batocera_gow.runtime.selection import ImageSelection

from .configuration import fail
from .identity import HOME
from .process import ProcessSupervisor, launch_process


def run_native_client(
    command: Sequence[str],
    env: Mapping[str, str],
    selection: ImageSelection,
) -> int:
    """Synchronize the independent LabWC output, then supervise the stock command.

    The supplied environment must identify the inner Wayland connection and
    immutable producer mode receipt. Failed admission does not launch a child.
    Once admitted, the child receives stdin EOF and its exit status is returned.
    """
    if selection.display_backend != "stock-labwc":
        fail("Native client requires stock LabWC")
    if not env.get("WAYLAND_DISPLAY") or "WAYLAND_SOCKET" in env:
        fail("Native client requires LabWC's independent inner connection")
    mode_file = env.get("GOW_SESSION_MODE_FILE")
    if not mode_file:
        fail("Native client requires the immutable producer mode receipt")
    mode = load_producer_mode(Path(mode_file))
    synchronized = ResolutionAdapter(mode=mode, environment=env).synchronize_startup()
    if synchronized.returncode:
        fail(f"Native output synchronization failed: {synchronized.stderr.strip()}")
    timing = supply_timing_default(home=HOME, producer_refresh=mode.refresh)
    sys.stderr.write(
        f"gow-full-x86: timing default {timing.disposition}, "
        f"producer nominal {mode.refresh} Hz\n"
    )
    for problem in timing.problems:
        sys.stderr.write(f"gow-full-x86: {problem}\n")
    # Stock LabWC -S closes stdin; application descendants need a deliberate EOF stream.
    client = ProcessSupervisor(
        partial(launch_process, stdin=subprocess.DEVNULL), time.monotonic, time.sleep
    )
    client.install_signals()
    try:
        return client.run_child(command, env)
    finally:
        client.close()
