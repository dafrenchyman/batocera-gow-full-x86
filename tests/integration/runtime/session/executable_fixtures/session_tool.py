#!/usr/bin/python3
"""Provide named subprocess peers for isolated runtime session lifecycles."""

import json
import os
import select
import signal
import sys
import time
from pathlib import Path
from types import SimpleNamespace


def ignore_reload(signum: int, frame: object) -> None:
    """Accept the stock default-context reload without ending the daemon."""
    del signum, frame


class Daemon:
    """Expose the stock hotkey daemon boundary used by the runtime loader."""

    def __init__(self, *, permanent: bool) -> None:
        """Retain the permanent-mode setting passed by the runtime loader."""
        self.permanent: bool = permanent
        self.input_devices: dict[str, object] = {}
        self.input_devices_by_fd: dict[int, object] = {}
        self.mappings_by_fd: dict[int, dict[int, str]] = {}
        self.poll = select.poll()

    def _Daemon__handle_actions(self, action: str, device: SimpleNamespace) -> None:  # noqa: N802  # Stock's name-mangled callback is the tested boundary.
        del action
        Path(device.device_node).read_bytes()
        if os.environ.get("HOTKEY_FIXTURE_CONFIG"):
            Path(os.environ["HOTKEY_FIXTURE_CONFIG"]).read_text(encoding="utf-8")

    def run(self) -> None:
        """Read forwarded nodes and remain alive after reload-handler readiness."""
        root = Path(os.environ["FIXTURE"])
        for name in ("unmounted-input", "mapped-input"):
            self._Daemon__handle_actions(
                "add", SimpleNamespace(device_node=str(root / name))
            )
        (root / "hotkeygen.pid").write_text(str(os.getpid()), encoding="utf-8")
        time.sleep(0.15)
        signal.signal(signal.SIGHUP, ignore_reload)
        time.sleep(60)


def main() -> int:
    """Act as the copied executable name while preserving each peer's argv."""
    root = Path(os.environ["FIXTURE"])
    name = Path(sys.argv[0]).name
    if name == "xauth":
        Path(sys.argv[2]).write_text(sys.argv[-1], encoding="utf-8")
    elif name == "Xwayland":
        (root / "bridge.pid").write_text(str(os.getpid()), encoding="utf-8")
        (root / "bridge-cookie").write_text(
            Path(sys.argv[sys.argv.index("-auth") + 1]).read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        if os.environ["FIXTURE_BRIDGE_CONNECT"] == "1":
            os.write(int(os.environ["WAYLAND_SOCKET"]), b"bridge-connected")
        time.sleep(float(os.environ["FIXTURE_BRIDGE_LIFETIME"]))
    elif name == "xset":
        cookie = root / "bridge-cookie"
        return int(
            not (
                os.environ["FIXTURE_BRIDGE_READY"] == "1"
                and cookie.exists()
                and cookie.read_text(encoding="utf-8")
                == Path(os.environ["XAUTHORITY"]).read_text(encoding="utf-8")
            )
        )
    elif name == "openbox":
        (root / "openbox.pid").write_text(str(os.getpid()), encoding="utf-8")
        time.sleep(60)
    elif name == "hotkeygen":
        if "--default-context" in sys.argv:
            os.kill(
                int((root / "hotkeygen.pid").read_text(encoding="utf-8")),
                signal.SIGHUP,
            )
        else:
            Daemon(permanent=True).run()
    elif name == "frontend":
        (root / "frontend.pid").write_text(str(os.getpid()), encoding="utf-8")
        (root / "frontend-env").write_text(
            json.dumps(dict(os.environ)), encoding="utf-8"
        )
        time.sleep(float(os.environ["FIXTURE_FRONTEND_LIFETIME"]))
    # batocera-resolution deliberately succeeds without a real compositor.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
