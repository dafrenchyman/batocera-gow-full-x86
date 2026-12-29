"""Test native display."""

import os
import select
import subprocess
import sys
from collections.abc import (
    Sequence,
)
from pathlib import (
    Path,
)

import pytest

from batocera_gow.runtime.diagnostics.emulators import probe as diagnostic_probe
from batocera_gow.runtime.diagnostics.input.receiver.evidence import (
    ProbeError,
    object_record,
)
from batocera_gow.runtime.display.x11 import (
    Desktop,
)
from batocera_gow.runtime.emulators.identity import (
    ProcessIdentity,
)
from batocera_gow.runtime.input.process_pins import (
    OwnedProcess,
    process_stat,
)
from batocera_gow.runtime.selection import (
    ImageSelection,
)

from .consumption_observers import local_input_view
from .global_patches import patch_original_global
from .resources import HELPERS


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "xcb",
        "missing-plugin",
        "conflicting-plugin",
        "no-window",
        "two-windows",
        "foreign-window",
    ],
)
def test_duckstation_wayland_readiness_requires_platform_mapping_and_one_surface(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    metadata_children: list[subprocess.Popen[bytes]],
    fault: str,
) -> None:
    """Model external Qt maps/toplevels, not native rendering or PID-window joins."""
    probe = diagnostic_probe.EmulatorProbe(
        tmp_path,
        case="psx-duckstation",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    child = subprocess.Popen(  # noqa: S603 - owned descriptor-only fixture, no guest or GPU.
        [sys.executable, "-I", "-S", str(HELPERS / "descriptor_consumer.py")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={**os.environ, "QT_QPA_PLATFORM": "xcb" if fault == "xcb" else "wayland"},
    )
    metadata_children.append(child)
    assert child.stdout is not None
    assert select.select([child.stdout], [], [], 3)[0]
    assert child.stdout.readline() == b"ready\n"
    maps = tmp_path / "observed-maps"
    paths = (
        []
        if fault == "missing-plugin"
        else ["/usr/lib/qt6/plugins/platforms/libqwayland.so"]
    )
    if fault == "conflicting-plugin":
        paths.append("/usr/lib/qt6/plugins/platforms/libqxcb.so")
    maps.write_text("".join("0-1 r--p 0 00:00 0 " + path + "\n" for path in paths))
    view = local_input_view({f"/proc/{child.pid}/maps": maps}, {}, maps)
    patch_original_global(monkeypatch=monkeypatch, name="Path", value=view)
    windows = {
        "no-window": "",
        "two-windows": "duckstation-qt: owned one\nduckstation-qt: owned two\n",
        "foreign-window": "foreign: unrelated\n",
    }.get(fault, "duckstation-qt: owned fixture\n")
    queries: list[list[str]] = []

    def toplevel_query(
        command: list[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        """Supply only the external stock toplevel command's protocol reply."""
        queries.append(command)
        return subprocess.CompletedProcess(command, 0, windows, "")

    monkeypatch.setattr(subprocess, "run", toplevel_query)
    pinned = ProcessIdentity(child.pid, process_stat(child.pid)[1])
    if fault in ("xcb", "conflicting-plugin", "foreign-window"):
        with pytest.raises(ProbeError):
            probe.display.duckstation_display(pinned)
    else:
        expected = child.pid if fault == "none" else None
        assert probe.display.duckstation_display(pinned) == expected
    assert queries == (
        []
        if fault in ("xcb", "missing-plugin", "conflicting-plugin")
        else [
            [
                "/usr/bin/wlrctl",
                "toplevel",
                "list",
                "app_id:duckstation-qt",
                "state:active",
            ]
        ]
    )
    if fault == "none":
        assert probe.result["display_protocol"] == "wayland"
        assert probe.result["backend_display"] == {
            "protocol": "wayland",
            "qt_platform": "wayland",
            "qt_platform_plugin": "/usr/lib/qt6/plugins/platforms/libqwayland.so",
            "active_toplevel_count": 1,
            "pid_window_join": "not provided by foreign-toplevel protocol",
        }


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "ambiguous",
        "inactive",
        "wrong-app",
        "wrong-title",
        "wrong-version",
        "not-fullscreen",
        "changed-actor",
    ],
)
def test_xemu_native_readiness_requires_exact_unique_active_fullscreen_surface(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """Foreign toplevels corroborate a live actor, never fabricate a PID join."""
    probe = diagnostic_probe.EmulatorProbe(
        directory=tmp_path,
        case="xbox-xemu",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    pinned = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    probe.emulator_identity = pinned
    probe.result["backend_identity"] = {"reported_version": {"version": "0.8.136"}}
    compositor = OwnedProcess(os.getpid())
    probe.native_compositor = compositor
    desktop = object.__new__(Desktop)
    desktop.native_compositor = compositor
    probe.desktop = desktop
    surface = "app.xemu.xemu: xemu | v0.8.136\n"
    if fault == "wrong-app":
        surface = "other: xemu | v0.8.136\n"
    elif fault == "wrong-title":
        surface = "app.xemu.xemu: Error\n"
    elif fault == "wrong-version":
        surface = "app.xemu.xemu: xemu | v0.8.134\n"
    elif fault == "ambiguous":
        surface *= 2

    def toplevel_query(
        args: Sequence[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        output = surface
        if (fault == "inactive" and "state:active" in args) or (
            fault == "not-fullscreen" and "state:fullscreen" in args
        ):
            output = ""
        if fault == "changed-actor":
            probe.emulator_identity = ProcessIdentity(pinned.pid, pinned.start + 1)
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(subprocess, "run", toplevel_query)
    try:
        if fault in ("wrong-app", "changed-actor"):
            with pytest.raises(ProbeError):
                probe.display.xemu_display(pinned)
        else:
            assert probe.display.xemu_display(pinned) == (
                pinned.pid if fault == "none" else None
            )
        if fault == "none":
            display = object_record(probe.result["backend_display"])
            assert (
                display["pid_window_join"]
                == "not provided by foreign-toplevel protocol"
            )
            assert (
                display["modal_transient_ancestry"]
                == "not provided by foreign-toplevel protocol"
            )
            assert display["actor"] == {"pid": pinned.pid, "start": pinned.start}
            assert "non_dialog" not in display
    finally:
        compositor.close()


@pytest.mark.parametrize("remaining", ["absent", "surviving", "foreign-app"])
def test_native_xemu_completion_checks_all_surfaces_not_only_active(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, remaining: str
) -> None:
    """An inactive surviving game window cannot earn disappearance evidence."""
    probe = diagnostic_probe.EmulatorProbe(
        directory=tmp_path,
        case="xbox-xemu",
        image_selection=ImageSelection("44", "v3", "stock-labwc"),
    )
    probe.emulator_identity = ProcessIdentity(os.getpid(), process_stat(os.getpid())[1])
    probe.result["display_protocol"] = "wayland"
    patch_original_global(
        monkeypatch=monkeypatch, name="input_permitted", value=lambda *_args: None
    )
    patch_original_global(
        monkeypatch=monkeypatch,
        name="native_request",
        value=lambda _request: {"default_context_reset": False, "receipt": None},
    )

    def query(
        args: Sequence[str], **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        assert "app_id:app.xemu.xemu" in args
        assert "state:active" not in args
        output = {
            "absent": "",
            "surviving": "app.xemu.xemu: xemu | v0.8.136\n",
            "foreign-app": "other: xemu | v0.8.136\n",
        }[remaining]
        return subprocess.CompletedProcess(args, 0, output, "")

    monkeypatch.setattr(subprocess, "run", query)
    if remaining == "foreign-app":
        with pytest.raises(ProbeError):
            probe.chords.completion()
    else:
        completed = probe.chords.completion()
        assert completed.window_absent is (remaining == "absent")
        assert completed.default_context_reset is False
        assert completed.hook_receipt is None
