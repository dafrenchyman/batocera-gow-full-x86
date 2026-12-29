"""Preserve separate stock and bridge loader environments."""

import json
import os
from pathlib import Path

import pytest

from batocera_gow.runtime.session import environment as session_environment
from batocera_gow.runtime.session import labwc_environment as labwc_session

from .environment_fixtures import RootedPaths


@pytest.mark.parametrize("debug", ["0", "1"])
def test_nvidia_selectors_separate_loaders_and_preserve_vendor_inputs(
    nvidia_payload: RootedPaths,
    debug: str,
) -> None:
    """Publish private selectors and architecture links without rewriting drivers."""
    paths = nvidia_payload
    directory = paths.root / "session"
    directory.mkdir()
    inputs = {
        path: path.read_bytes() for path in paths("/usr/nvidia/share").rglob("*.json")
    }
    env = {
        "GOW_DEBUG": debug,
        "LD_LIBRARY_PATH": "/stock/application",
        "LD_PRELOAD": "/stock/interposer.so",
        "GOW_BRIDGE_LIBRARY_PATH": "/bridge/lib",
        "GOW_MESA_DRIVERS": "/bridge/dri",
        "GOW_FIXTURE_LABEL": "fixture-session",
    }
    bridge, application = session_environment.nvidia_environments(
        env=env, runtime=directory, role="legacy-x11"
    )
    assert env["LD_LIBRARY_PATH"] == "/stock/application"
    assert bridge["LD_LIBRARY_PATH"] == (
        f"{paths('/usr/nvidia/lib')}:{paths('/usr/nvidia/lib32')}:/bridge/lib"
    )
    assert application["LD_LIBRARY_PATH"].endswith(":/stock/application")
    assert bridge["LIBGL_DRIVERS_PATH"] == "/bridge/dri"
    assert "LIBGL_DRIVERS_PATH" not in application
    assert bridge["LD_PRELOAD"] == "/stock/interposer.so"
    assert application["LD_PRELOAD"] == (
        f"{directory}/injected-cuda/$LIB/libcuda.so.1:"
        f"{directory}/injected-cuda/$LIB/libGLX_nvidia.so.0:/stock/interposer.so"
    )
    for environment in (bridge, application):
        assert environment["GOW_DEBUG"] == debug
        assert environment["GOW_FIXTURE_LABEL"] == "fixture-session"
        assert environment["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"
        assert environment["VK_DRIVER_FILES"] == str(directory / "nvidia-vulkan.json")
    for name, library in (
        ("nvidia-egl.json", "libEGL_nvidia.so.0"),
        ("nvidia-vulkan.json", "libGLX_nvidia.so.0"),
        ("10_wayland.json", "libnvidia-egl-wayland.so.1"),
    ):
        assert json.loads((directory / name).read_text(encoding="utf-8")) == {
            "file_format_version": "1.0.0",
            "ICD": {
                "library_path": str(paths("/usr/nvidia/lib") / library),
                "api_version": "1.3.275",
            },
            "vendor_extension": {"keep": True},
        }
    for token, architecture in (("lib64", "lib"), ("lib", "lib32")):
        for library in ("libcuda.so.1", "libGLX_nvidia.so.0"):
            link = directory / "injected-cuda" / token / library
            assert link.is_symlink()
            assert link.readlink() == paths(f"/usr/nvidia/{architecture}/{library}")
    assert {path: path.read_bytes() for path in inputs} == inputs


@pytest.mark.parametrize("debug", ["0", "1"])
def test_native_gpu_environment_keeps_cuda_without_global_glx_interposition(
    nvidia_payload: RootedPaths, monkeypatch: pytest.MonkeyPatch, debug: str
) -> None:
    """Native GLES keeps real vendor selection without shadowing GLVND symbols."""
    paths = nvidia_payload
    directory = paths.root / "native-session"
    directory.mkdir()
    root_runtime = paths.root / "native-control"
    root_runtime.mkdir()
    for module in ("pcm", "ctl"):
        paths.file(f"/usr/lib/alsa-lib/libasound_module_{module}_pulse.so")

    def gpu_pair(*, requested: str | None) -> tuple[Path, Path]:
        assert requested == "/dev/dri/renderD128"
        return Path("/dev/dri/card1"), Path("/dev/dri/renderD128")

    monkeypatch.setattr(labwc_session, "select_gpu", gpu_pair)
    original = {
        "GOW_DEBUG": debug,
        "LD_PRELOAD": "/operator/interposer.so",
        "LD_LIBRARY_PATH": "/stock/application",
        "WLR_RENDER_DRM_DEVICE": "/dev/dri/renderD128",
        "PULSE_SERVER": "/owned/pulse-socket",
        "PULSE_SINK": "owned-sink",
        "PULSE_SOURCE": "owned-source",
    }
    application = labwc_session.prepare_native_environment(
        env=original,
        runtime=directory,
        root_runtime=root_runtime,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    assert application["LD_PRELOAD"] == (
        f"{directory}/injected-cuda/$LIB/libcuda.so.1:/operator/interposer.so"
    )
    assert application["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"
    assert application["GOW_DEBUG"] == debug
    assert application["LD_LIBRARY_PATH"].endswith(":/stock/application")
    assert application["WLR_RENDER_DRM_DEVICE"] == "/dev/dri/renderD128"
    assert original["LD_PRELOAD"] == "/operator/interposer.so"
    assert json.loads((root_runtime / "gpu.json").read_text()) == {
        "primary": "/dev/dri/card1",
        "render": "/dev/dri/renderD128",
    }


@pytest.mark.parametrize(
    ("damage", "reason"),
    [
        ("device", "NVIDIA device"),
        ("manifest", "invalid NVIDIA driver manifest"),
        ("platform", "missing injected NVIDIA EGL platform library"),
        ("cuda32", "missing injected NVIDIA CUDA library"),
    ],
)
def test_nvidia_startup_refuses_incomplete_injection(
    damage: str, reason: str, nvidia_payload: RootedPaths
) -> None:
    """Reject incomplete payloads instead of silently selecting appliance drivers."""
    paths = nvidia_payload
    directory = paths.root / "session"
    directory.mkdir()
    if damage == "manifest":
        paths.file("/usr/nvidia/share/vulkan/icd.d/nvidia_icd.json", "[]")
    else:
        names = {
            "device": "/dev/nvidiactl",
            "platform": "/usr/nvidia/lib/libnvidia-egl-wayland.so.1",
            "cuda32": "/usr/nvidia/lib32/libcuda.so.1",
        }
        paths(names[damage]).unlink()
    with pytest.raises(RuntimeError, match=reason):
        session_environment.nvidia_environments(
            env={}, runtime=directory, role="legacy-x11"
        )
