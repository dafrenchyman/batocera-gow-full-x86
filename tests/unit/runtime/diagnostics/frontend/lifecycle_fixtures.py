"""Observe frontend and menu lifetimes around synthetic display responses."""

import io
import json
import os
import select
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import TextIO

import pytest
from PIL import Image, ImageDraw

from batocera_gow.runtime import resources
from tests.unit.runtime.diagnostics.frontend.menu_fixtures import MenuProbe
from tests.unit.runtime.diagnostics.frontend.process_fixtures import (
    OwnedFrontend,
    owned_root_command,
)


def menu_frame(*, populated: bool, background: str = "#121417") -> bytes:
    """Draw a visible menu shell, adding low-contrast labels only when ready."""
    with Image.new("RGB", (64, 32), background) as frame, io.BytesIO() as encoded:
        draw = ImageDraw.Draw(frame)
        draw.line((5, 2, 17, 2), fill="white")
        draw.rectangle((22, 4, 61, 7), outline="blue")
        draw.line((2, 29, 12, 29), fill="white")
        if populated:
            draw.text((25, 8), "Load Core", fill="#1f2124")
            draw.text((25, 18), "Playlists", fill="#1f2124")
        frame.save(encoded, format="PNG")
        return encoded.getvalue()


class FrontendLifecycle(MenuProbe):
    """Keep frontend proc checks and menu cleanup real around synthetic displays."""

    def __init__(self, directory: Path) -> None:
        """Record captures and expose deterministic display-boundary failures."""
        super().__init__(directory)
        self.captures: list[str] = []
        self.return_focus_checks = 0
        self.fault = "none"
        self.ready = directory / "ready"
        self.status = directory / "input.json"
        self.lease = directory / "lease.json"
        self.app_pid = 0
        self.frontend: OwnedFrontend | None = None
        self.pixels = io.BytesIO(menu_frame(populated=True))
        self.wayland_frames: Iterator[bytes] = iter(())
        self.wayland_attempts = 0
        self.x11_frame: bytes | None = None

    def launch(
        self,
        command: Sequence[str],
        *,
        env: Mapping[str, str] | None,
        stdout: TextIO | int | None,
        stderr: int | None,
        pass_fds: Sequence[int],
    ) -> subprocess.Popen[bytes]:
        """Start both actual owned menu groups, refusing the selected late start."""
        self.context = (
            "wayland" if not self.children or self.fault == "x11-fallback" else "gl_sdl"
        )
        if self.fault == "second-client" and self.context == "gl_sdl":
            raise FileNotFoundError
        return super().launch(
            command=command,
            env=env,
            stdout=stdout,
            stderr=stderr,
            pass_fds=pass_fds,
        )

    def assert_started_menus_closed(self) -> None:
        """Require every started menu group reaped and its writer stream closed."""
        for child, (stream, _) in zip(self.children, self.streams, strict=True):
            assert child.returncode is not None
            with pytest.raises(ChildProcessError):
                os.waitpid(child.pid, os.WNOHANG)
            assert stream.closed

    def assert_menus_closed(self) -> None:
        """Require both groups reaped and both borrowed writer streams closed."""
        assert len(self.children) == 2
        self.assert_started_menus_closed()
        for protocol in ("wayland", "x11"):
            assert (self.directory / f"retroarch-{protocol}.log").read_text()

    def publish(self, path: Path, data: bytes) -> None:
        """Observe closed started writers even when the second launch was refused."""
        resources.publish_bytes(path, data)
        if path.suffix == ".png":
            self.captures.append(path.name)
        if path.name == "retroarch-x11.log":
            self.assert_started_menus_closed()
            self.withdraw("before")

    def withdraw(self, boundary: str) -> None:
        """Mutate actual lease, flag, status or frontend lifetime at one boundary."""
        if self.fault == boundary + "-exit":
            with os.fdopen(os.pidfd_open(self.app_pid), "rb") as handle:
                os.kill(self.app_pid, 15)
                assert select.select([handle], [], [], 5)[0]
        elif self.fault == boundary + "-flag":
            self.ready.rename(self.directory / "old-ready")
            self.ready.touch()
        elif self.fault == boundary + "-status":
            replacement = self.directory / "replacement.json"
            value = json.loads(self.status.read_text())
            value["input_fds"] = [43]
            replacement.write_text(json.dumps(value))
            subprocess.run(  # noqa: S603 - only the owned replacement status fixture.
                owned_root_command("chown", "0:0", str(replacement)),
                check=True,
                timeout=5,
            )
            replacement.replace(self.status)
        elif self.fault == boundary + "-revoke":
            self.lease.unlink()
        elif self.fault == boundary + "-reparent":
            assert self.frontend is not None
            self.frontend.reparent()

    def return_active(self) -> bool:
        """Delay activation independently of actual menu-group exit and reaping."""
        self.assert_menus_closed()
        assert not list(self.directory.glob("*.working"))
        self.return_focus_checks += 1
        if (
            self.fault in ("return-focus-delayed", "return-focus-revoke")
            and self.return_focus_checks == 1
        ):
            if self.fault == "return-focus-revoke":
                self.lease.unlink()
            return False
        return self.fault != "before-focus" and not (
            self.fault == "during-focus" and "frontend-returned.png" in self.captures
        )

    def run_tool(
        self, args: Sequence[str], **_options: object
    ) -> subprocess.CompletedProcess[str] | subprocess.CompletedProcess[bytes]:
        """Supply display responses only, after checking actual process lifetimes."""
        if args[0] == "/usr/bin/wlrctl":
            live = [child for child in self.children if child.poll() is None]
            if live:
                if self.fault == "menu-focus" and self.wayland_attempts >= 2:
                    return subprocess.CompletedProcess(args, 0, "other: Other\n", "")
                return subprocess.CompletedProcess(
                    args, 0, "retroarch: RetroArch\n", ""
                )
            if len(self.children) == 2 and not self.return_active():
                return subprocess.CompletedProcess(args, 0, "other: Other\n", "")
            return subprocess.CompletedProcess(
                args, 0, "emulationstation: Batocera\n", ""
            )
        if args[0] == "/usr/bin/wlr-randr":
            return subprocess.CompletedProcess(
                args,
                0,
                json.dumps(
                    [
                        {
                            "name": "WL-1",
                            "enabled": True,
                            "modes": [
                                {
                                    "current": True,
                                    "width": 64,
                                    "height": 32,
                                    "refresh": 0,
                                }
                            ],
                        }
                    ]
                ),
                "",
            )
        assert args[0] == "/usr/bin/grim"
        return self.screencopy(args)

    def screencopy(self, args: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
        """Model stock grim responses around the real owned menu lifetimes."""
        if len(self.children) == 1 and self.children[0].poll() is None:
            self.wayland_attempts += 1
            if self.wayland_attempts > 1:
                self.withdraw("menu")
            return subprocess.CompletedProcess(
                args, 0, next(self.wayland_frames, self.pixels.getvalue()), b""
            )
        if (
            self.x11_frame is not None
            and len(self.children) == 2
            and self.children[1].poll() is None
        ):
            return subprocess.CompletedProcess(args, 0, self.x11_frame, b"")
        if len(self.children) == 2 and all(
            child.poll() is not None for child in self.children
        ):
            self.assert_menus_closed()
            assert not list(self.directory.glob("*.working"))
            self.withdraw("during")
            if self.fault == "late-capture":
                raise subprocess.CalledProcessError(1, args)
            if self.fault == "late-png":
                return subprocess.CompletedProcess(args, 0, b"not a PNG", b"")
        staged = self.directory / "fixture-frontend.png"
        pixels = (
            staged.read_bytes()
            if not self.children and staged.exists()
            else self.pixels.getvalue()
        )
        return subprocess.CompletedProcess(args, 0, pixels, b"")
