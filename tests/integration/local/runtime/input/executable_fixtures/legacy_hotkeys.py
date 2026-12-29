"""Expose an external stock-device boundary to the public legacy command."""

import errno
import json
import os
import runpy
import select
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from batocera_gow.runtime.input import legacy_hotkeys as runtime

STOCK_ACTION_NAME = "_Daemon__handle_actions"


class Device:
    """Retain a real open character-device generation behind an event adapter."""

    def __init__(self, path: str, *, fault: str) -> None:
        """Open the actual fixture node while modeling its evdev operations."""
        self.path: str = path
        self.fd: int = os.open(path, os.O_RDONLY)
        self.fault: str = fault

    def fileno(self) -> int:
        """Return the owned kernel descriptor, not a synthetic integer."""
        return self.fd

    def capabilities(self) -> dict[int, list[int]]:
        """Model evdev's ioctl response while validating the real descriptor."""
        os.fstat(self.fd)
        if self.fault == "ioctl-error":
            raise PermissionError(errno.EACCES, "unrelated device refusal")
        return {1: [139]}

    def close(self) -> None:
        """Close each fixture-owned descriptor exactly once."""
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


class Daemon:
    """Represent an external stock API; drive events to an independent receiver."""

    def __init__(self, *, permanent: bool) -> None:
        """Initialize independently owned stock registrations and output."""
        if not permanent:
            message = "required permanent lifetime changed"
            raise RuntimeError(message)
        self.input_devices: dict[str, Device] = {}
        self.input_devices_by_fd: dict[int, Device] = {}
        self.mappings_by_fd: dict[int, dict[int, str]] = {}
        self.poll: select.poll = select.poll()
        self.devices: list[Device] = []
        self.fault: str = sys.argv[2]
        self.node: Path = Path(sys.argv[1]) / "event"
        self.output: int = int(sys.argv[3])

    def handle_actions(self, action: str, device: runtime.StockInputDevice) -> None:
        """Model only the external registration API the adapter borrows."""
        if action == "add":
            if self.fault == "mapping-error":
                message = "unrelated mapping"
                raise KeyError(message)
            opened = Device(device.device_node, fault=self.fault)
            self.devices.append(opened)
            self.input_devices[device.device_node] = opened
            self.input_devices_by_fd[opened.fd] = opened
            self.mappings_by_fd[opened.fd] = {139: "SPACE"}
            self.poll.register(opened, select.POLLIN)
        elif action == "remove":
            if self.fault == "remove-error":
                message = "unrelated remove"
                raise KeyError(message)
            opened = self.input_devices.pop(device.device_node)
            self.poll.unregister(opened)
            del self.input_devices_by_fd[opened.fd]
            del self.mappings_by_fd[opened.fd]
            opened.close()

    def forward(self) -> None:
        """Deliver one source chord through every live registered stock mapping."""
        for descriptor in self.input_devices_by_fd:
            action = self.mappings_by_fd[descriptor][139]
            os.write(self.output, f"{action}:press\n{action}:release\n".encode("ascii"))

    def run(self) -> None:
        """Keep output and real descriptor lifetime observable across node changes."""
        node = SimpleNamespace(device_node=str(self.node))
        self.node.symlink_to("/dev/null")
        try:
            handler = getattr(self, STOCK_ACTION_NAME)
            handler("add", node)
            if self.fault == "context-error":
                message = "unrelated context"
                raise KeyError(message)
            handler("add", node)
            self.forward()
            old = self.devices[0]
            if self.fault in ("replacement", "unregister-error"):
                if self.fault == "unregister-error":
                    self.poll.unregister(self.devices[0])
                self.node.unlink()
                self.node.symlink_to("/dev/zero")
                handler("add", node)
                if old.fd != -1:
                    message = "superseded descriptor remains open"
                    raise RuntimeError(message)
                self.forward()
            handler("remove", node)
            self.forward()
            self.node.unlink()
            self.node.symlink_to("/dev/zero")
            handler("add", node)
            self.forward()
            handler("remove", node)
            self.forward()
        finally:
            for opened in self.devices:
                opened.close()


setattr(Daemon, STOCK_ACTION_NAME, Daemon.handle_actions)


def main() -> None:
    """Enter the production legacy command with an external executable boundary."""
    try:
        with (
            patch.object(shutil, "which", return_value="/fixture/hotkeygen"),
            patch.object(runpy, "run_path", return_value={"Daemon": Daemon}),
        ):
            runtime.run_hotkeys()
    except Exception as error:
        sys.stdout.write(
            json.dumps({"exception_class": type(error).__name__, "error": str(error)})
            + "\n"
        )
        raise SystemExit(23) from error


if __name__ == "__main__":
    main()
