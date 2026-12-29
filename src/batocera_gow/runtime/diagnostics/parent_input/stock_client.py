"""Own combined and disconnected installed input child transactions."""

import os
import signal
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from batocera_gow.runtime.resources import RUNTIME_ROOT

from .records import ROOT, record


def wait_for_marker(
    path: Path,
    children: Sequence[subprocess.Popen[bytes]],
    *,
    deadline: float,
    exited: str,
    expired: str,
) -> None:
    """Wait only while every explicitly owned child remains alive."""
    while not path.exists():
        if any(child.poll() is not None for child in children):
            raise RuntimeError(exited)
        if time.monotonic() >= deadline:
            raise TimeoutError(expired)
        time.sleep(0.01)


def reap_children(children: Sequence[subprocess.Popen[bytes] | None]) -> None:
    """Reap only children created by this finite fixture transaction."""
    for child in children:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=3)


def start_receiver(backend: str) -> subprocess.Popen[bytes]:
    """Run the installed entry point independently of the container cwd."""
    return subprocess.Popen(  # noqa: S603 - current interpreter and fixed owned receiver entry.
        [
            sys.executable,
            str(RUNTIME_ROOT / "parent_input_probe.py"),
            "client",
            "--backend",
            backend,
        ],
    )


def combined_client(backend: str) -> int:
    """Run the installed probe unchanged except its explicit title rendezvous."""
    environment = {
        **os.environ,
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
        "GOW_EMULATOR_CASE": "mrboom-mrboom",
        "GOW_MRBOOM_DISPLAY": backend,
        "GOW_PARENT_INPUT_CHECKPOINT": "1",
        "SDL_AUDIODRIVER": "dummy",
    }
    probe = subprocess.Popen(  # noqa: S603 - fixed installed Python/probe, disposable app environment.
        ["/usr/bin/python3", str(RUNTIME_ROOT / "emulator_probe.py")],
        env=environment,
    )
    receiver: subprocess.Popen[bytes] | None = None
    try:
        wait_for_marker(
            ROOT / "stock-checkpoint.json",
            (probe,),
            deadline=time.monotonic() + 60,
            exited="Installed stock probe exited before its title checkpoint",
            expired="Installed stock probe title readiness deadline",
        )
        receiver = start_receiver(backend)
        wait_for_marker(
            ROOT / "receiver-complete",
            (receiver, probe),
            deadline=time.monotonic() + 18,
            exited="Combined input consumer exited before completion",
            expired="Combined input receiver deadline",
        )
        (ROOT / "receiver-stop").touch()
        if receiver.wait(timeout=3) != 0:
            message = "Combined input receiver failed"
            raise RuntimeError(message)
        subprocess.run(  # noqa: S603 - fixed wlrctl command, stock backend-selected app identity.
            [
                "/usr/bin/wlrctl",
                "toplevel",
                "activate",
                "app_id:com.libretro.RetroArch"
                if backend == "wayland"
                else "title:RetroArch",
            ],
            timeout=2,
            check=True,
        )
        (ROOT / "stock-continue").touch()
        return probe.wait(timeout=60)
    finally:
        reap_children((receiver, probe))


def disconnect_client(backend: str) -> int:
    """Lose the authenticated probe peer without sending a controller release."""
    environment = {
        **os.environ,
        "GOW_NATIVE_RESULTS": "/home/retro/.native-evidence",
        "GOW_EMULATOR_CASE": "mrboom-mrboom",
        "GOW_MRBOOM_DISPLAY": backend,
        "GOW_PARENT_INPUT_CHECKPOINT": "1",
        "GOW_PARENT_INPUT_HOLD_SOURCE": "1",
        "SDL_AUDIODRIVER": "dummy",
    }
    probe = subprocess.Popen(  # noqa: S603 - fixed installed Python/probe, disposable app environment.
        ["/usr/bin/python3", str(RUNTIME_ROOT / "emulator_probe.py")],
        env=environment,
    )
    receiver: subprocess.Popen[bytes] | None = None
    try:
        wait_for_marker(
            ROOT / "stock-checkpoint.json",
            (probe,),
            deadline=time.monotonic() + 60,
            exited="Installed held-source probe exited before title",
            expired="Installed held-source title deadline",
        )
        receiver = start_receiver(backend)
        deadline = time.monotonic() + 40
        wait_for_marker(
            ROOT / "disconnect-held-source",
            (receiver, probe),
            deadline=deadline,
            exited="Held-source consumer exited before owner-loss control",
            expired="Held-source owner-loss request deadline",
        )
        # SIGTERM is handled by the installed probe and would run its explicit
        # cleanup. Abrupt peer death must leave release to the production owner.
        probe.kill()
        status = probe.wait(timeout=3)
        if status != -signal.SIGKILL:
            message = "Owned probe did not terminate by the requested signal"
            raise RuntimeError(message)
        record(
            ROOT / "probe-owner-loss.json",
            {
                "schema": 1,
                "pid": probe.pid,
                "returncode": status,
                "release_sent_by_fixture": False,
            },
        )
        wait_for_marker(
            ROOT / "parent-terminal-request.json",
            (receiver,),
            deadline=deadline,
            exited="Parent receiver exited before terminal request",
            expired="Held parent terminal request deadline",
        )
        # Only parent display destruction may end this phase; no test release.
        return receiver.wait(timeout=15)
    finally:
        reap_children((receiver, probe))
