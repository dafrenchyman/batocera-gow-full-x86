"""Owned emulator display operations."""

import os
import re
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from batocera_gow.runtime.diagnostics.emulators.process_metadata import (
    process_environment,
)
from batocera_gow.runtime.diagnostics.emulators.records import integer, record, text
from batocera_gow.runtime.diagnostics.frontend.identity import native_status
from batocera_gow.runtime.diagnostics.input.receiver.evidence import ProbeError, require
from batocera_gow.runtime.display.producer import ProducerMode, load_producer_mode
from batocera_gow.runtime.display.session_timing import inspect_retroarch_timing
from batocera_gow.runtime.display.x11 import Desktop
from batocera_gow.runtime.emulators.identity import ProcessIdentity
from batocera_gow.runtime.input.process_pins import OwnedProcess

if TYPE_CHECKING:
    from batocera_gow.runtime.diagnostics.emulators.contracts.context import (
        ProbeContext,
    )


class Display:
    """Borrow the probe lifetime for display operations."""

    def __init__(self, probe: "ProbeContext") -> None:
        """Borrow existing state without acquiring or duplicating resources."""
        self.probe = probe

    def legacy_xenia_window(self) -> dict[str, object] | None:
        """Read and retain only the original live owned Xenia render window."""
        process = OwnedProcess(self.probe.pinned_emulator().pid)
        try:
            window = self.probe.active_desktop().menu_window(process)
        finally:
            process.close()
        if window is not None:
            window_id = integer(window["window"])
            require(
                self.probe.original_x11_window in (None, window_id),
                "Original Xenia render window changed",
            )
            self.probe.original_x11_window = window_id
        return window

    def standalone_output(self) -> bool:
        """Combine selected-disc access and backend render-window observations."""
        backend_display: dict[str, object] = {}
        disc_open = self.probe.media.selected_disc_access(backend_display)
        native_xemu = not self.probe.stock.legacy and self.probe.case.backend == "xemu"
        if not self.probe.stock.legacy and self.probe.case.backend in (
            "duckstation",
            "xemu",
        ):
            observe_display = (
                self.xemu_display if native_xemu else self.duckstation_display
            )
            render = observe_display(self.probe.pinned_emulator()) is not None
            backend_display.update(record(self.probe.result.get("backend_display", {})))
        else:
            xemu_version = (
                text(
                    record(
                        record(self.probe.result["backend_identity"])[
                            "reported_version"
                        ]
                    )["version"]
                )
                if self.probe.case.backend == "xemu"
                else None
            )
            render = self.probe.active_desktop().render_window(
                pid=self.probe.pinned_emulator().pid,
                application=self.probe.case.backend,
                xemu_version=xemu_version,
            )
            if (
                self.probe.stock.legacy
                and self.probe.case.backend == "xenia-canary"
                and render
            ):
                window = self.legacy_xenia_window()
                if window is None:
                    return False
                backend_display["window"] = window
                backend_display["protocol"] = "x11"
        backend_display["selected_disc_open"] = disc_open
        backend_display["render_window"] = render
        if not native_xemu:
            backend_display["non_dialog"] = render
        self.probe.result["backend_display"] = backend_display
        return disc_open and bool(render)

    def duckstation_display(self, pinned: ProcessIdentity) -> int | None:
        """Require the pinned client's actual Qt platform plugin and active surface."""
        environment = process_environment(pinned.pid, (b"QT_QPA_PLATFORM",))
        require(
            environment.get(b"QT_QPA_PLATFORM") == b"wayland",
            "Stock native DuckStation Qt platform differs",
        )
        plugin = "/usr/lib/qt6/plugins/platforms/libqwayland.so"
        with Path(f"/proc/{pinned.pid}/maps").open(encoding="utf-8") as stream:
            mapped = {line.rstrip().split()[-1] for line in stream if "/" in line}
        if plugin not in mapped:
            return None
        require(
            "/usr/lib/qt6/plugins/platforms/libqxcb.so" not in mapped,
            "DuckStation loaded conflicting Qt platforms",
        )
        self.probe.result.update(qt_platform="wayland", qt_platform_plugin=plugin)
        self.probe.result["display_protocol"] = "wayland"
        windows = self.native_windows(active=True)
        self.probe.result["backend_display"] = {
            "protocol": "wayland",
            "qt_platform": "wayland",
            "qt_platform_plugin": plugin,
            "active_toplevel_count": len(windows),
            "pid_window_join": "not provided by foreign-toplevel protocol",
        }
        return pinned.pid if len(windows) == 1 else None

    def xemu_display(self, pinned: ProcessIdentity) -> int | None:
        """Corroborate a pinned stock actor with exact native surface state.

        Foreign-toplevel cannot join a surface to a PID or expose modal/transient
        ancestry. The actor and authenticated compositor remain independently
        pinned; no X11/nonmodal assertion is inferred from the native title.
        """
        compositor = self.probe.native_compositor
        if compositor is None:
            message = "Authenticated native xemu compositor pin missing"
            raise ProbeError(message)
        require(
            compositor.valid()
            and self.probe.active_desktop().native_compositor is compositor,
            "Authenticated native xemu compositor pin missing or changed",
        )
        actor = OwnedProcess(pinned.pid)
        try:
            require(
                actor.start == pinned.start
                and actor.valid()
                and self.probe.pinned_emulator() == pinned,
                "Pinned native xemu actor changed before observation",
            )
            version = text(
                record(
                    record(self.probe.result["backend_identity"])["reported_version"]
                )["version"]
            )
            require(
                re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) is not None,
                "Observed native xemu version missing",
            )
            windows = self.native_windows(active=False)
            active = self.native_windows(active=True)
            fullscreen = self.native_windows(active=True, fullscreen=True)
            require(
                actor.valid()
                and self.probe.pinned_emulator() == pinned
                and compositor.valid(),
                "Pinned native xemu actor or compositor changed during observation",
            )
            expected = ["app.xemu.xemu: xemu | v" + version]
            ready = windows == active == fullscreen == expected
            self.probe.result["display_protocol"] = "wayland"
            self.probe.result["backend_display"] = {
                "protocol": "wayland",
                "app_id": "app.xemu.xemu",
                "title": "xemu | v" + version if ready else None,
                "toplevel_count": len(windows),
                "active_toplevel_count": len(active),
                "fullscreen_toplevel_count": len(fullscreen),
                "unique_active_fullscreen": ready,
                "actor": {"pid": actor.pid, "start": actor.start},
                "actor_unchanged": True,
                "compositor": {"pid": compositor.pid, "start": compositor.start},
                "listener_authentication": "SO_PEERCRED-owned-compositor-listener",
                "pid_window_join": "not provided by foreign-toplevel protocol",
                "modal_transient_ancestry": "not provided by foreign-toplevel protocol",
            }
            return pinned.pid if ready else None
        finally:
            actor.close()

    def open_desktop(self) -> None:
        """Retain the authenticated native listener with its X11 connection."""
        if self.probe.stock.legacy:
            self.probe.desktop = Desktop()
            return
        status = native_status(Path("/run/gow-full-x86-input-transport.json"))
        if status is None:
            message = "Native compositor receipt missing"
            raise ProbeError(message)
        compositor = OwnedProcess(integer(status["compositor_pid"]))
        try:
            require(
                compositor.start == status["compositor_start"],
                "Native compositor identity changed before X11 connection",
            )
            self.probe.desktop = Desktop(native_compositor=compositor)
        except BaseException:
            compositor.close()
            raise
        self.probe.native_compositor = compositor

    def native_windows(self, *, active: bool, fullscreen: bool = False) -> list[str]:
        """Read real stock toplevels; protocol metadata does not provide a PID join."""
        app_id = {
            "duckstation": "duckstation-qt",
            "libretro": "com.libretro.RetroArch",
            "xemu": "app.xemu.xemu",
        }[self.probe.case.backend]
        command = [
            "/usr/bin/wlrctl",
            "toplevel",
            "list",
            "app_id:" + app_id,
        ]
        if active:
            command.append("state:active")
        if fullscreen:
            command.append("state:fullscreen")
        result = subprocess.run(  # noqa: S603 - fixed stock query and closed filter only.
            command,
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        require(
            result.returncode == 0 and not result.stderr,
            "Stock native toplevel observation failed",
        )
        lines = result.stdout.splitlines()
        require(
            all(line.startswith(app_id + ": ") for line in lines),
            "Stock native toplevel filter returned another application",
        )
        return lines

    def live_gl_context(self) -> str | None:
        """Reduce only actually available live stock output to one GL route."""
        if self.probe.launcher_output is None:
            message = "Stock emulator output observer missing"
            raise ProbeError(message)
        output, _ = self.probe.launcher_output.snapshot_available()
        if output is None:
            return None
        contexts: set[bytes] = set(
            re.findall(rb'\[GL(?:Core)?\] Found GL context: "([^"]+)"', output)
        )
        if not contexts:
            return None
        require(len(contexts) == 1, "Stock emulator reports ambiguous GL contexts")
        context = next(iter(contexts)).decode("ascii")
        require(
            context in ("wayland", "gl_sdl"),
            "Stock emulator GL context is outside the observed supported routes",
        )
        return context

    def x11_stock_display(
        self, pinned: ProcessIdentity, mode: ProducerMode, context: str | None
    ) -> int | None:
        """Join the original authenticated X11 stock window and selected geometry."""
        if self.probe.desktop is None:
            self.open_desktop()
        if self.probe.stock.legacy:
            require(
                self.probe.active_desktop().dimensions() == (mode.width, mode.height),
                "Actual X11 display geometry differs from the producer",
            )
        process = OwnedProcess(pinned.pid)
        try:
            window = self.probe.active_desktop().menu_window(process)
        finally:
            process.close()
        title = None
        if window is not None:
            raw_title = self.probe.active_desktop().window_title(
                integer(window["window"])
            )
            if isinstance(raw_title, bytes):
                title = raw_title.decode("utf-8")
        self.probe.result["backend_display"] = {
            "protocol": "x11",
            "observed_gl_context": context,
            "window": window,
            "title": title,
            "width": mode.width,
            "height": mode.height,
        }
        # Stock SDL may retain its generic RetroArch title. Core/content
        # identity and the exact owned window are established independently.
        if self.probe.case.system == "mrboom" and not title:
            return None
        if window is not None and self.probe.original_x11_window is None:
            # Fresh readiness may disappear before the pinned process exits.
            # Completion must still query the originally authenticated window.
            self.probe.original_x11_window = integer(window["window"])
        return pinned.pid if window is not None else None

    def native_display(self, pinned: ProcessIdentity) -> int | None:
        """Corroborate real backend, pinned core and active stock application."""
        context = None
        protocol = "x11"
        if not self.probe.stock.legacy:
            context = self.live_gl_context()
            if context is None:
                return None
            protocol = "wayland" if context == "wayland" else "x11"
        # Stock43 runCommand logs child output only after communicate returns.
        # Its authenticated live window admits readiness; actual GL-context proof
        # is required separately after unforced original-launcher completion.
        if self.probe.case.system == "mrboom":
            require(
                protocol == self.probe.mrboom_display,
                "Actual stock MrBoom backend differs from selected consumer route",
            )
        self.probe.result["display_protocol"] = protocol
        mode = (
            ProducerMode.from_environment(os.environ)
            if self.probe.stock.legacy
            else load_producer_mode(Path(os.environ["GOW_SESSION_MODE_FILE"]))
        )
        command = [
            os.fsdecode(item)
            for item in Path(f"/proc/{pinned.pid}/cmdline").read_bytes().split(b"\0")
            if item
        ]
        timing = inspect_retroarch_timing(
            argv=command,
            producer_refresh=mode.refresh,
            generated_config=Path(
                "/userdata/system/configs/retroarch/retroarchcustom.cfg"
            ),
            resolved_configfile=None,
            cwd=Path(f"/proc/{pinned.pid}/cwd").resolve(strict=True),
        )
        self.probe.result["session_timing"] = {
            "producer": asdict(mode),
            "inspection": {
                "generated_config_selected": timing.generated_config_selected,
                "config_files": [str(path) for path in timing.config_files],
                "configured_refresh": str(timing.configured_refresh),
                "refresh_source": str(timing.refresh_source),
                "agrees": timing.agrees,
                "problems": list(timing.problems),
            },
        }
        require(
            timing.agrees, "Selected MrBoom refresh differs from its fresh producer"
        )
        if protocol == "x11":
            return self.x11_stock_display(pinned, mode, context)
        windows = self.native_windows(active=True)
        self.probe.result["backend_display"] = {
            "protocol": protocol,
            "observed_gl_context": context,
            "active_toplevel": windows[0] if len(windows) == 1 else None,
            "pid_window_join": "not provided by foreign-toplevel protocol",
            "width": mode.width,
            "height": mode.height,
        }
        if self.probe.case.system == "mrboom" and (
            len(windows) != 1 or "Mr.Boom" not in windows[0]
        ):
            return None
        return pinned.pid if len(windows) == 1 else None

    def complete_legacy_mrboom_display(self, transition: dict[str, object]) -> None:
        """Validate buffered GL evidence only after genuine stock completion.

        This annotates the retained live-window observation with the actual
        context reported after exit, never a requested configuration value.
        Missing, truncated, ambiguous or unsupported output refuses success.
        """
        interaction = record(transition.get("interaction"))
        require(
            transition.get("same_emulator_exited") is True
            and transition.get("launcher_code") == 0
            and transition.get("forced_teardown") is False
            and interaction.get("window_absent") is True
            and self.probe.active_launcher().poll() == 0
            and not self.probe.forced,
            "Buffered MrBoom context preceded original stock completion",
        )
        if self.probe.launcher_output is None:
            message = "Stock emulator output observer missing"
            raise ProbeError(message)
        output = self.probe.launcher_output.read_complete(timeout=0.25)
        if output is None:
            message = "Buffered MrBoom output is incomplete"
            raise ProbeError(message)
        contexts = set(
            re.findall(rb'\[GL(?:Core)?\] Found GL context: "([^"]+)"', output)
        )
        require(
            contexts == {b"gl_sdl"},
            "Buffered MrBoom GL context differs from the selected X11 route",
        )
        display = record(transition.get("stock_launch_display"))
        display["observed_gl_context"] = "gl_sdl"
        display["gl_context_observation"] = "after-original-launcher-exit"
