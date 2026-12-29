"""Observe native environment, GPU selection and raw-input refusal."""

from pathlib import Path

import pytest

from batocera_gow.runtime.session.labwc_environment import (
    native_environment,
    select_gpu,
)
from batocera_gow.runtime.session.labwc_services import reject_raw_input_access


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_clients_do_not_inherit_legacy_toolkit_or_parent_socket(
    tmp_path: Path, debug: str
) -> None:
    """Native children use the inner socket and unchanged explicit loader/audio."""
    parent = {
        "GOW_DEBUG": debug,
        "WAYLAND_SOCKET": "17",
        "WAYLAND_DISPLAY": "wolf-outer",
        "DISPLAY": ":0",
        "XAUTHORITY": "/old/cookie",
        "SDL_VIDEODRIVER": "x11",
        "SDL_VIDEO_DRIVER": "x11",
        "QT_QPA_PLATFORM": "xcb",
        "LD_LIBRARY_PATH": "/usr/nvidia/lib:/usr/lib",
        "PULSE_SINK": "owned-session",
        "PATH": "/usr/bin:/bin",
    }
    result = native_environment(parent, tmp_path)
    assert result["XDG_RUNTIME_DIR"] == str(tmp_path)
    assert result["GOW_DEBUG"] == debug
    assert result["XDG_SESSION_TYPE"] == "wayland"
    assert result["XDG_CURRENT_DESKTOP"] == "labwc"
    assert result["LD_LIBRARY_PATH"] == "/usr/nvidia/lib:/usr/lib"
    assert result["PULSE_SINK"] == "owned-session"
    assert result["PATH"].startswith("/opt/gow-full-x86/resolution-bin:")
    assert (
        not {
            "WAYLAND_SOCKET",
            "WAYLAND_DISPLAY",
            "DISPLAY",
            "XAUTHORITY",
            "SDL_VIDEODRIVER",
            "SDL_VIDEO_DRIVER",
            "QT_QPA_PLATFORM",
        }
        & result.keys()
    )
    assert parent["WAYLAND_SOCKET"] == "17"


def gpu_node(devices: Path, sysfs: Path, name: str, gpu: Path) -> Path:
    """Use a real character device and a separate simulated sysfs identity."""
    devices.mkdir(exist_ok=True)
    node = devices / name
    node.symlink_to("/dev/null")
    (sysfs / name).mkdir(parents=True)
    (sysfs / name / "device").symlink_to(gpu)
    return node


def test_gpu_selection_requires_matching_primary_not_merely_any_card(
    tmp_path: Path,
) -> None:
    """A mismatched exposed primary cannot authorize rendering on another GPU."""
    devices, sysfs = tmp_path / "dev", tmp_path / "sys"
    first, second = tmp_path / "gpu-first", tmp_path / "gpu-second"
    first.mkdir()
    second.mkdir()
    render = gpu_node(devices, sysfs, "renderD128", first)
    gpu_node(devices, sysfs, "card0", second)
    with pytest.raises(RuntimeError, match="matching exposed primary"):
        select_gpu(devices=devices, sysfs=sysfs)
    primary = gpu_node(devices, sysfs, "card1", first)
    assert select_gpu(devices=devices, sysfs=sysfs) == (primary, render)


def test_multiple_exposed_render_nodes_require_explicit_selection(
    tmp_path: Path,
) -> None:
    """Enumeration order is not a GPU policy or a fallback."""
    devices, sysfs = tmp_path / "dev", tmp_path / "sys"
    first, second = tmp_path / "gpu-first", tmp_path / "gpu-second"
    first.mkdir()
    second.mkdir()
    render = gpu_node(devices, sysfs, "renderD128", first)
    gpu_node(devices, sysfs, "renderD129", second)
    primary = gpu_node(devices, sysfs, "card1", first)
    with pytest.raises(RuntimeError, match="explicit exposed render"):
        select_gpu(devices=devices, sysfs=sysfs)
    assert select_gpu(requested=str(render), devices=devices, sysfs=sysfs) == (
        primary,
        render,
    )


def test_explicit_raw_input_diagnostic_refuses_actual_open_authority(
    tmp_path: Path,
) -> None:
    """An explicitly diagnosed openable node must not be reported confined."""
    node = tmp_path / "raw-input"
    node.touch()
    with pytest.raises(RuntimeError, match="raw UInput access"):
        reject_raw_input_access(node)
    node.unlink()
    with pytest.raises(FileNotFoundError):
        reject_raw_input_access(node)
